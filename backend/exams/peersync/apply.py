"""Runs the operations the plan gave this system, through the same store functions the application uses."""

from collections import Counter
from pathlib import Path
from uuid import uuid4

from django.conf import settings

from exams.ai import embeddings
from exams.ai.foundry import is_enabled
from exams.core.images import CONTENT_TYPES
from exams.peersync import canon, snapshot
from exams.peersync.documents import join
from exams.questions import flags as flag_rules
from exams.store import attempts, catalog, files, lifecycle, notes, panels, progress, questions, study, users
from exams.store import flags as flag_store
from exams.store.clients import table
from exams.store.records import Attempt, Exam, Flag, Panel, Progress, Provider, Question, Study, User
from exams.store.tables import save_record


class Applier:
    def __init__(self, own_folder, pictures_folder):
        self.pictures_folder = Path(pictures_folder)
        self.images = {(row["hash"], row["extension"]): row["name"] for row in snapshot.read(own_folder, "images")}
        self.panel_ids = {(row["exam"], row["key"]): row["data"]["id"] for row in snapshot.read(own_folder, "panels")}
        self.done = Counter()
        self.touched, self.changed = set(), []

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
        for slug in sorted(self.touched):
            if catalog.get_exam(slug, include_deleted=True):
                lifecycle.recount(slug)
        for question in self.changed:
            embeddings.refresh_later(question)
        return self.done

    def do_provider(self, op):
        if catalog.get_provider(op["data"]["slug"], include_deleted=True) is None:
            catalog.save_provider(Provider.from_dict(op["data"]))

    def do_provider_settings(self, op):
        provider = catalog.get_provider(op["slug"], include_deleted=True)
        if provider is not None:
            catalog.save_provider(Provider.from_dict({**provider.to_dict(), **op["fields"]}))
            self.done["provider_settings"] += 1

    def do_exam_settings(self, op):
        def change(exam):
            for name, value in op["fields"].items():
                setattr(exam, name, value)

        if catalog.update_exam(op["slug"], change) is not None:
            self.done["exam_settings"] += 1

    def do_exam(self, op):
        if catalog.get_exam(op["data"]["slug"], include_deleted=True) is None:
            catalog.save_exam(Exam.from_dict(self.real(op["data"])))
            self.touched.add(op["data"]["slug"])

    def do_areas(self, op):
        def add(exam):
            for name in op["names"]:
                if name.casefold() not in {area["name"].casefold() for area in exam.areas}:
                    exam.areas = [
                        *exam.areas,
                        {"id": exam.take_area_id(), "name": name, "position": len(exam.areas) + 1},
                    ]

        catalog.update_exam(op["exam"], add)

    def do_panel(self, op):
        data = self.real(op["data"])
        if panels.get_panel(op["exam"], data["id"]) is not None:
            data = {**data, "id": uuid4().hex[:16]}
        panels.save_panel(Panel.from_dict(data))
        self.panel_ids[(op["exam"], op["key"])] = data["id"]
        self.touched.add(op["exam"])

    def do_user(self, op):
        if users.get_user(op["data"]["id"]) is None:
            data = op["data"]
            if users.find_user(data["username"]) is not None:
                data = {**data, "username": f"{data['username']}-{data['id'][-6:]}"}
            users.save_user(User.from_dict(data))

    def area_id(self, exam_slug, name):
        exam = catalog.get_exam(exam_slug, include_deleted=True)
        wanted = (name or "").casefold()
        return next((area["id"] for area in exam.areas if area["name"].casefold() == wanted), 0) if name else 0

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

    def do_delete_exam(self, op):
        lifecycle.delete_exam(op["slug"])
        self.touched.discard(op["slug"])
        self.done["exams_deleted"] += 1

    def do_conflict(self, op):
        question = questions.get_question(op["exam"], op["number"])
        if question is not None:
            flag_rules.create_sync_conflict(question, self.real(op["fields"]), op["origin"])
            self.done["conflicts"] += 1

    def do_doc(self, op):
        data, kind, user, exam = self.real(op["data"]), op["kind"], op["user"], op["exam"]
        if kind == "progress":
            now = progress.get_progress(user, exam).to_dict()
            joined = join("progress", now, data) if now["results"] or now["responses"] else data
            progress.save_progress(Progress.from_dict({**joined, "user": user}))
        elif kind == "study":
            now = study.get_study(user, exam).to_dict()
            joined = join("study", now, data) if now["questions"] or now["tags"] or now["marked"] else data
            save_record("study", user, exam, Study.from_dict({**joined, "user": user}))
        elif kind == "notes":
            for number, note in data.items():
                table("notes").upsert(
                    {
                        "PartitionKey": user,
                        "RowKey": notes.row_key(exam, int(number)),
                        "text": note["text"],
                        "updated_at": note["updated_at"],
                    }
                )
        elif kind == "attempts":
            for attempt in data.values():
                attempts.save_attempt(Attempt.from_dict({**attempt, "user": user}))
        else:
            for flag in data.values():
                flag_store.save_flag(Flag.from_dict(flag))
        self.done[f"{kind}_written"] += 1


def apply_plan(ops, own_folder, pictures_folder):
    return Applier(own_folder, pictures_folder).run(ops)
