"""One system's synced data as canonical JSON lines in a folder, and the way back into memory."""

import json
from pathlib import Path

from exams.peersync import canon
from exams.store import catalog, exports, files, panels, questions

KINDS = (
    "providers",
    "exams",
    "panels",
    "questions",
    "images",
    "exports",
)

PDF_MAX_BYTES = 100 * 1024 * 1024
PDF_FOLDER = "pdfs"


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


def provider_row(provider, pictures):
    """The provider with its logo as the picture's hash, so both systems can compare and copy it."""
    row = provider.to_dict()
    picture = pictures.of(provider.logo) if provider.logo else None
    row["logo"] = f"sync-image:{picture[0]}.{picture[1]}" if picture else ""
    return row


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


def export_rows(exam_providers):
    """The finished PDFs both systems may exchange: ready, built for everybody (not for one owner) and not huge."""
    rows = []
    for (slug, key), record in sorted(exports.all_exports().items()):
        provider = exam_providers.get(slug)
        if provider and record.status == "ready" and record.generated_at and not record.options.get("owner"):
            if 0 < record.size <= PDF_MAX_BYTES:
                rows.append(
                    {
                        "exam": slug,
                        "key": key,
                        "provider": provider,
                        "generated_at": record.generated_at,
                        "record": {
                            "options": record.options,
                            "source_version": record.source_version,
                            "requested_at": record.requested_at,
                            "generated_at": record.generated_at,
                            "size": record.size,
                        },
                    }
                )
    return rows


def load(folder):
    return {kind: read(folder, kind) for kind in KINDS}


def export_snapshot(folder, say=print):
    """Write everything the sync compares."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    pictures = canon.Pictures()
    all_exams = catalog.list_exams(include_deleted=True)
    write(folder, "providers", [provider_row(item, pictures) for item in catalog.list_providers(include_deleted=True)])
    write(folder, "exams", [item.to_dict() for item in all_exams])
    panel_rows, question_rows = [], []
    for position, exam in enumerate(all_exams, 1):
        found_panels, found_questions = exam_rows(exam, pictures)
        say(f"  exam {position}/{len(all_exams)} {exam.slug}: {len(found_questions)} questions")
        panel_rows += found_panels
        question_rows += found_questions
    say(f"  questions read: {len(question_rows)}")
    write(folder, "panels", panel_rows)
    write(folder, "questions", question_rows)
    write(folder, "images", [{"name": n, "hash": p[0], "extension": p[1]} for n, p in pictures.found.items() if p])
    pdfs = export_rows({exam.slug: exam.provider for exam in all_exams if not exam.deleted_at})
    write(folder, "exports", pdfs)
    say(f"  pdfs read: {len(pdfs)}")


def pack_pictures(plan_pictures, own_folder, folder):
    """Copy the pictures wanted from this system ([[hash, extension]]) into `folder`, named by hash."""
    own = {(row["hash"], row["extension"]): row["name"] for row in read(own_folder, "images")}
    Path(folder).mkdir(parents=True, exist_ok=True)
    for sha, extension in map(tuple, plan_pictures):
        name = own.get((sha, extension))
        data = files.get("uploads", name) if name else None
        if data is not None:
            Path(folder, f"{sha}.{extension}").write_bytes(data)


def pack_pdfs(wanted, own_folder, folder):
    """Copy the PDFs wanted from this system ([[exam, key]]) into `folder/pdfs/<exam>/<key>.pdf`, streamed."""
    own = {(row["exam"], row["key"]): row for row in read(own_folder, "exports")}
    for slug, key in map(tuple, wanted):
        row = own.get((slug, key))
        found = files.open_stream("exports", exports.pdf_name(row["provider"], slug, key)) if row else None
        if found is None:
            continue
        target = Path(folder, PDF_FOLDER, slug, f"{key}.pdf")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("wb") as handle:
            for chunk in found[0]:
                handle.write(chunk)
