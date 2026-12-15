"""Writes the question bank as upload packages (the inverse of `upload_packages`): one folder per exam
with exam.json in the public v2 format plus its pictures, and providers.json.
"""

import hashlib
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

from exams.ai.links import link_location
from exams.core.images import image_extension
from exams.imports.walk import walk_strings
from exams.questions.schema import FORMAT, check_question, from_internal
from exams.store import catalog, files, panels, questions

IMAGE_LINK = re.compile(r"(!\[[^\]]{0,300}\]\()(/api/(?:media|uploads)/[^)\s\[]{1,2000})((?:\s+\"[^\"]{0,300}\")?\))")
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
UNVERIFIED_NOTE = "Unverified in the source system."


class Pictures:
    """The pictures of one exam: stored links become `images/<content hash>.<ext>` and the bytes are kept."""

    def __init__(self):
        self.found, self.missing = {}, set()

    def rewrite(self, text):
        def replace(match):
            location = link_location(match.group(2))
            data = files.get(*location) if location else None
            if data is None:
                self.missing.add(match.group(2))
                return match.group(0)
            extension = image_extension(data[:12]) or match.group(2).rsplit(".", 1)[-1].lower()
            name = f"images/{hashlib.sha1(data).hexdigest()[:20]}.{extension}"
            self.found[name] = data
            return f"{match.group(1)}{name}{match.group(3)}"

        return IMAGE_LINK.sub(replace, text)


def question_of(row, area_names, only_verified, include_retired):
    """The v2 question of a stored one, or None when it is left out."""
    if (row.retired and not include_retired) or (only_verified and row.status != "Verified"):
        return None
    out = from_internal(row.type, row.stem, row.explanation, row.answer_text, row.payload)
    head = {"type": out.pop("type"), "source_number": row.number}
    if area_names.get(row.area_id):
        head["area"] = area_names[row.area_id]
    out = {**head, **out}
    if row.panel_id:
        out["case_study"] = row.panel_id
    if row.source_url:
        out["source_url"] = row.source_url
    if row.retired:
        out["retired"] = True
    if row.status != "Verified":
        out["notes"] = [UNVERIFIED_NOTE]
    return out


def exam_document(exam, provider, only_verified=False, include_retired=False):
    """(document, pictures, skipped, invalid numbers) of one exam, or None when it has no question to write."""
    area_names = {area["id"]: area["name"] for area in sorted(exam.areas, key=lambda area: area["position"])}
    rows = questions.scan(exam.slug, retired="show")
    stored = questions.fetch_exam(exam.slug, [row["number"] for row in rows])
    built = [
        (number, question_of(stored[number], area_names, only_verified, include_retired)) for number in sorted(stored)
    ]
    kept = [(number, question) for number, question in built if question]
    if not kept:
        return None
    used = list(dict.fromkeys(question["case_study"] for _, question in kept if "case_study" in question))
    case_studies = []
    for panel_id in used:
        panel = panels.get_panel(exam.slug, panel_id)
        if panel is None:
            continue
        entry = {"id": panel.id, "kind": panel.kind, "title": panel.title}
        if panel.markdown:
            entry["text"] = panel.markdown
        if panel.html:
            entry["html"] = panel.html
        case_studies.append(entry)
    known = {entry["id"] for entry in case_studies}
    pictures = Pictures()
    document = {
        "format": FORMAT,
        "provider": provider.name if provider else exam.provider,
        "exam": {
            "code": exam.code,
            "title": exam.title,
            **{key: value for key, value in (("official_url", exam.official_url), ("level", exam.level)) if value},
            **({"description": exam.description} if exam.description else {}),
            **({"retired": True} if exam.is_retired else {}),
        },
        "areas": list(area_names.values()),
        **({"case_studies": case_studies} if case_studies else {}),
        "questions": [
            {key: value for key, value in question.items() if key != "case_study" or value in known}
            for _, question in kept
        ],
    }
    document = walk_strings(document, pictures.rewrite)
    invalid = [number for (number, _), item in zip(kept, document["questions"]) if check_question(item)]
    return document, pictures, len(built) - len(kept), invalid


def dumps(document):
    return json.dumps(document, indent=2, ensure_ascii=False) + "\n"


def write_package(root, provider_slug, exam_slug, document, pictures):
    folder = Path(root) / provider_slug / exam_slug
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    if pictures.found:
        (folder / "images").mkdir()
    (folder / "exam.json").write_text(dumps(document), encoding="utf-8")
    for name, data in pictures.found.items():
        (folder / name).write_bytes(data)


def write_providers(root, slugs, merge):
    path = Path(root) / "providers.json"
    entries = json.loads(path.read_text(encoding="utf-8")) if merge and path.exists() else {}
    for slug in slugs:
        provider = catalog.get_provider(slug, include_deleted=True)
        if provider:
            entries[slug] = {"name": provider.name, "levels": provider.levels}
    path.write_text(dumps(dict(sorted(entries.items()))), encoding="utf-8")


def zip_folder(root):
    """`<root>.zip` with a stable order and fixed timestamps, so the same content gives the same file."""
    root = Path(root)
    target = root.parent / f"{root.name}.zip"
    handle = io.BytesIO()
    with zipfile.ZipFile(handle, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            info = zipfile.ZipInfo(path.relative_to(root).as_posix(), ZIP_TIME)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            archive.writestr(info, path.read_bytes())
    target.write_bytes(handle.getvalue())
    return target


def export_packages(root, exams, only_verified=False, include_retired=False, merge=False, say=print):
    """Writes the given exams below `root`; returns the number of exams written."""
    Path(root).mkdir(parents=True, exist_ok=True)
    providers, written = [], 0
    for exam in exams:
        provider = catalog.get_provider(exam.provider, include_deleted=True)
        built = exam_document(exam, provider, only_verified, include_retired)
        if built is None:
            say(f"{exam.slug}: no questions to write, skipped")
            continue
        document, pictures, skipped, invalid = built
        write_package(root, exam.provider, exam.slug, document, pictures)
        providers.append(exam.provider)
        written += 1
        say(
            f"{exam.slug}: {len(document['questions'])} questions, {len(pictures.found)} pictures"
            + (f", {skipped} left out" if skipped else "")
        )
        if pictures.missing:
            say(f"  warning: {len(pictures.missing)} picture links have no stored file and stay as they are")
        if invalid:
            say(f"  warning: questions {invalid} do not pass the v2 check")
    write_providers(root, sorted(set(providers)), merge)
    return written
