"""Runs the operations the plan gave this system, through the same store functions the application uses."""

from collections import Counter
from pathlib import Path
from uuid import uuid4

from django.conf import settings

from exams.ai import embeddings
from exams.ai.foundry import is_enabled
from exams.core.images import CONTENT_TYPES
from exams.peersync import canon, snapshot
from exams.peersync.canon import PLACEHOLDER
from exams.questions import flags as flag_rules
from exams.store import catalog, exports, files, lifecycle, notes, panels, progress, questions, study
from exams.store import flags as flag_store
from exams.store.records import Exam, ExportRecord, Panel, Provider, Question


class Applier:
    def __init__(self, own_folder, pictures_folder):
        self.pictures_folder = Path(pictures_folder)
        self.images = {(row["hash"], row["extension"]): row["name"] for row in snapshot.read(own_folder, "images")}
        self.panel_ids = {(row["exam"], row["key"]): row["data"]["id"] for row in snapshot.read(own_folder, "panels")}
        self.done = Counter()
        self.touched, self.changed, self.arranged = set(), [], {}

    def link_of(self, sha, extension):
        name = self.images.get((sha, extension))
        if name is None:
            packed = self.pictures_folder / f"{sha}.{extension}"
            if not packed.exists():
                raise FileNotFoundError(f"The picture {sha}.{extension} was not packed")
            name = f"questions/{uuid4().hex}.{extension}"
            files.put("uploads", name, packed.read_bytes(), CONTENT_TYPES.get(extension, "application/octet-stream"))
            self.images[(sha, extension)] = name
            self.done["pictures_stored"] += 1
        return f"{settings.UPLOAD_URL}{name}"

    def real(self, value):
        return canon.materialised(value, self.link_of)

    def run(self, ops):
        for op in ops:
            getattr(self, f"do_{op['op']}")(op)
        self.drop_unused_areas()
        for slug in sorted(self.touched):
            if catalog.get_exam(slug, include_deleted=True):
                lifecycle.recount(slug)
        for question in self.changed:
            embeddings.refresh_later(question)
        return self.done

    def logo_name(self, value):
        """A new file for a logo given as a picture placeholder, never shared with a question picture; "" stays empty."""
        found = PLACEHOLDER.fullmatch(value or "")
        if not found:
            return ""
        sha, extension = found.groups()
        packed = self.pictures_folder / f"{sha}.{extension}"
        own = self.images.get((sha, extension))
        data = packed.read_bytes() if packed.exists() else files.get("uploads", own) if own else None
        if data is None:
            raise FileNotFoundError(f"The picture {sha}.{extension} was not packed")
        name = f"providers/{uuid4().hex}.{extension}"
        files.put("uploads", name, data, CONTENT_TYPES.get(extension, "application/octet-stream"))
        self.done["pictures_stored"] += 1
        return name

    def do_provider(self, op):
        if catalog.get_provider(op["data"]["slug"], include_deleted=True) is None:
            data = {**op["data"], "logo": self.logo_name(op["data"].get("logo"))}
            catalog.save_provider(Provider.from_dict(data))

    def do_provider_settings(self, op):
        provider = catalog.get_provider(op["slug"], include_deleted=True)
        if provider is not None:
            fields = {
                **op["fields"],
                **({"logo": self.logo_name(op["fields"]["logo"])} if "logo" in op["fields"] else {}),
            }
            catalog.save_provider(Provider.from_dict({**provider.to_dict(), **fields}))
            if fields.get("logo") and provider.logo.startswith("providers/"):
                files.delete("uploads", provider.logo)
            self.done["provider_settings"] += 1

    def do_exam_settings(self, op):
        names = op["fields"].get("areas")

        def change(exam):
            for name, value in op["fields"].items():
                if name != "areas":
                    setattr(exam, name, value)
            if names is not None:
                arrange(exam, names)

        if catalog.update_exam(op["slug"], change) is not None:
            if names is not None:
                self.arranged[op["slug"]] = names
            self.done["exam_settings"] += 1

    def drop_unused_areas(self):
        """Areas the other system no longer has go once no question uses them, after the questions have moved."""
        for slug, names in self.arranged.items():
            kept = {name.casefold() for name in names}
            used = {row.get("area_id") for row in questions.scan(slug, include_deleted=True, retired="show")}

            def drop(exam):
                left = [area for area in exam.areas if area["name"].casefold() in kept or area["id"] in used]
                exam.areas = [{**area, "position": position} for position, area in enumerate(left, 1)]

            catalog.update_exam(slug, drop)

    def do_exam(self, op):
        if catalog.get_exam(op["data"]["slug"], include_deleted=True) is None:
            catalog.save_exam(Exam.from_dict(self.real(op["data"])))
            self.touched.add(op["data"]["slug"])

    def do_panel(self, op):
        data = self.real(op["data"])
        if panels.get_panel(op["exam"], data["id"]) is not None:
            data = {**data, "id": uuid4().hex[:16]}
        panels.save_panel(Panel.from_dict(data))
        self.panel_ids[(op["exam"], op["key"])] = data["id"]
        self.touched.add(op["exam"])

    def area_id(self, exam_slug, name):
        """The id of the area called `name`, which is added when this exam does not have it yet."""
        if not name:
            return 0
        exam = catalog.get_exam(exam_slug, include_deleted=True)
        found = next((area["id"] for area in exam.areas if area["name"].casefold() == name.casefold()), 0)
        if not found:
            exam = catalog.update_exam(
                exam_slug, lambda current: arrange(current, [*(a["name"] for a in current.areas), name])
            )
            found = next(area["id"] for area in exam.areas if area["name"].casefold() == name.casefold())
        return found

    def build(self, op, question):
        row = op["row"]
        for name, value in self.real(row["fields"]).items():
            setattr(question, name, value)
        question.area_id = self.area_id(op["exam"], row["area"])
        question.panel_id = self.panel_ids.get((op["exam"], row["panel"]), "") if row["panel"] else ""
        question.updated_at = row["updated_at"]
        question.updated_by = "sync"
        return question

    def is_duplicate(self, question):
        """Whether the exam holds a question this close (SIMILARITY_STRONG); with no model nothing counts as one."""
        if not is_enabled():
            return False
        found = embeddings.search(question.exam, question.type, question.stem, question.answer_text, question.payload)
        return any(score >= settings.SIMILARITY_STRONG for score, _ in found)

    def do_question(self, op):
        if op["mode"] == "update":
            question = questions.get_question(op["exam"], op["number"])
            if question is None:
                return
            questions.save_question(self.build(op, question))
            self.done["updated"] += 1
        else:
            question = self.build(op, Question(exam=op["exam"], number=op["number"], type=op["row"]["fields"]["type"]))
            if self.is_duplicate(question):
                self.done["skipped_as_near_duplicate"] += 1
                return
            questions.create_question(question)
            self.done["created"] += 1
        self.touched.add(op["exam"])
        self.changed.append(question)

    def do_delete(self, op):
        exam, number = op["exam"], op["number"]
        question = questions.get_question(exam, number)
        if question is None:
            return
        elsewhere = questions.uploaded_images_of_exam(exam, except_number=number)
        for name in questions.uploaded_images(question) - elsewhere:
            files.delete("uploads", name)
        questions.delete_question(exam, number)
        embeddings.remove_question(exam, number)
        progress.forget_question(exam, number)
        study.forget_question(exam, number)
        notes.forget_question(exam, number)
        flag_store.delete_for_question(exam, number)
        self.touched.add(exam)
        self.done["deleted"] += 1

    def do_pdf(self, op):
        exam = catalog.get_exam(op["exam"])
        source = self.pictures_folder / snapshot.PDF_FOLDER / op["exam"] / f"{op['key']}.pdf"
        if exam is None or not source.exists():
            self.done["pdfs_missing"] += 1
            return
        files.put_file("exports", exports.pdf_name(exam.provider, op["exam"], op["key"]), source, "application/pdf")
        exports.save_export(ExportRecord(exam=op["exam"], key=op["key"], status="ready", **op["record"]))
        self.done["pdfs_stored"] += 1

    def do_delete_exam(self, op):
        lifecycle.delete_exam(op["slug"])
        self.touched.discard(op["slug"])
        self.done["exams_deleted"] += 1

    def do_conflict(self, op):
        question = questions.get_question(op["exam"], op["number"])
        if question is not None:
            flag_rules.create_sync_conflict(question, self.real(op["fields"]), op["origin"])
            self.done["conflicts"] += 1


def arrange(exam, names):
    """Give the exam the areas `names` in that order; ids of areas it has stay, others follow after them."""
    have = {area["name"].casefold(): area for area in exam.areas}
    wanted = [{**(have.get(name.casefold()) or {"id": exam.take_area_id()}), "name": name} for name in names]
    rest = [area for area in exam.areas if area["name"].casefold() not in {name.casefold() for name in names}]
    exam.areas = [{**area, "position": position} for position, area in enumerate([*wanted, *rest], 1)]


def apply_plan(ops, own_folder, pictures_folder):
    return Applier(own_folder, pictures_folder).run(ops)
