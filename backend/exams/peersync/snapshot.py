"""One system's synced data as canonical JSON lines in a folder, and the way back into memory."""

import json
from pathlib import Path

from exams.peersync import canon
from exams.store import catalog, files, flags, panels, questions, users
from exams.store.backend import Where
from exams.store.clients import table
from exams.store.documents import decode
from exams.store.records import Attempt, Progress, Study

KINDS = (
    "providers",
    "exams",
    "panels",
    "questions",
    "users",
    "progress",
    "study",
    "notes",
    "attempts",
    "flags",
    "images",
)


def write(folder, kind, rows):
    with Path(folder, f"{kind}.jsonl").open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def read(folder, kind):
    path = Path(folder, f"{kind}.jsonl")
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def panel_key(panel, pictures):
    return canon.digest(pictures.canonical([panel.kind, panel.title, panel.html, panel.markdown]))


def question_row(question, area_names, panel_keys, pictures):
    fields = pictures.canonical({name: getattr(question, name) for name in canon.KEPT})
    area = area_names.get(question.area_id)
    panel = panel_keys.get(question.panel_id, "")
    return {
        "exam": question.exam,
        "number": question.number,
        "ident": canon.identity_of(fields),
        "hash": canon.body_hash(fields, area, panel),
        "area": area,
        "panel": panel,
        "updated_at": question.updated_at or question.created_at,
        "fields": fields,
    }


def exam_rows(exam, pictures):
    area_names = {area["id"]: area["name"] for area in exam.areas}
    panel_rows, panel_keys = [], {}
    for panel in panels.list_panels(exam.slug):
        key = panel_keys[panel.id] = panel_key(panel, pictures)
        data = pictures.canonical(panel.to_dict())
        panel_rows.append({"exam": exam.slug, "key": key, "data": data})
    stored = questions.scan(exam.slug, include_deleted=True, retired="show")
    found = questions.fetch_exam(exam.slug, [row["number"] for row in stored]).values()
    return panel_rows, [question_row(question, area_names, panel_keys, pictures) for question in found]


def records_of(name, record_class):
    return [record_class.from_dict(decode(row)) for row in table(name).query(Where())]


def note_rows():
    for row in table("notes").query(Where()):
        exam, _, number = row["RowKey"].rpartition("|")
        yield {
            "user": row["PartitionKey"],
            "exam": exam,
            "number": int(number),
            "text": row["text"],
            "updated_at": row.get("updated_at", ""),
        }


def load(folder):
    return {kind: read(folder, kind) for kind in KINDS}


def export_snapshot(folder, excluded=(), say=print):
    """Write everything the sync compares; passwords never leave the system."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    pictures = canon.Pictures()
    all_exams = catalog.list_exams(include_deleted=True)
    write(folder, "providers", [item.to_dict() for item in catalog.list_providers(include_deleted=True)])
    write(folder, "exams", [item.to_dict() for item in all_exams])
    panel_rows, question_rows = [], []
    for position, exam in enumerate(all_exams, 1):
        if position % 20 == 0 or position == len(all_exams):
            say(f"  exams read: {position}/{len(all_exams)}")
        found_panels, found_questions = exam_rows(exam, pictures)
        panel_rows += found_panels
        question_rows += found_questions
    say(f"  questions read: {len(question_rows)}")
    write(folder, "panels", panel_rows)
    write(folder, "questions", question_rows)
    skipped = {item.lower() for item in excluded}
    say("  reading users and their documents")
    people = [u for u in users.list_users() if not {u.id.lower(), u.username.lower(), u.email.lower()} & skipped]
    write(folder, "users", [{**user.to_dict(), "password_hash": ""} for user in people])
    wanted = {user.id for user in people}
    write(folder, "progress", [r.to_dict() for r in records_of("progress", Progress) if r.user in wanted])
    write(folder, "study", [r.to_dict() for r in records_of("study", Study) if r.user in wanted])
    write(folder, "notes", [row for row in note_rows() if row["user"] in wanted])
    write(folder, "attempts", [r.to_dict() for r in records_of("attempts", Attempt) if r.user in wanted])
    write(folder, "flags", [pictures.canonical(f.to_dict()) for f in flags.all_rows() if f.user in wanted | {"sync"}])
    write(folder, "images", [{"name": n, "hash": p[0], "extension": p[1]} for n, p in pictures.found.items() if p])


def pack_pictures(plan_pictures, own_folder, folder):
    """Copy the pictures wanted from this system ([[hash, extension]]) into `folder`, named by hash."""
    own = {(row["hash"], row["extension"]): row["name"] for row in read(own_folder, "images")}
    Path(folder).mkdir(parents=True, exist_ok=True)
    for sha, extension in map(tuple, plan_pictures):
        name = own.get((sha, extension))
        data = files.get("uploads", name) if name else None
        if data is not None:
            Path(folder, f"{sha}.{extension}").write_bytes(data)
