"""Turns an uploaded JSON or ZIP into reviewable candidates: validate, stage images, find the closest questions."""

import json
import logging
import os
import tempfile

from django.conf import settings
from rest_framework.exceptions import ValidationError

from exams.ai import tracing
from exams.ai.budget import BudgetExhausted
from exams.ai.foundry import EmbeddingUnavailable
from exams.core.images import CONTENT_TYPES
from exams.imports.formats import archive, images, json_format
from exams.imports.jobs import area_stage, completeness, panel_rescue, state
from exams.imports.jobs.areas import merged_areas
from exams.imports.matching import duplicates, panel_match
from exams.imports.matching.panel_text import panel_text
from exams.store import catalog, files, imports
from exams.store import panels as panel_store
from exams.store.backend import RowNotFound

logger = logging.getLogger(__name__)

WAITING = "Waiting for a worker"
MAX_DRAFT_CHARS = 200_000


class NotWaiting(Exception):
    pass


def source_name(job_id):
    return f"{job_id}/source"


def image_prefix(job_id):
    return f"/api/imports/{job_id}/images/"


def fail(job_id, message, reason=""):
    state.set_fields(job_id, status="failed", error=message, reason=reason)


def message_of(error):
    detail = error.detail
    return "; ".join(f"{key}: {value}" for key, value in detail.items()) if isinstance(detail, dict) else str(detail)


def category_of(errors, top_score):
    if errors:
        return "attention"
    return "duplicate" if top_score >= settings.SIMILARITY_THRESHOLD else "clean"


def exam_areas(job, meta, area_names, raw):
    """The areas to validate against: the exam's own, or the file's list (else the names its questions
    use) for a proposed exam.
    """
    if job.exam:
        exam = catalog.get_exam(job.exam)
        if exam is None:
            return None
        return merged_areas(exam.areas, area_names) if job.mode == "replace" and area_names else exam.areas
    names = area_names or sorted(
        {
            name
            for question in raw
            if isinstance(question, dict)
            for name in [question.get("area") or question.get("topic")]
            if isinstance(name, str) and name.strip()
        }
    )
    return [{"id": position, "name": name} for position, name in enumerate(names, 1)]


def claim(job_id, status="processing", started="Reading the file"):
    """The job when it waits for a worker in `status` (now marked as started), else None; two workers
    cannot both get it.
    """

    def mark(stored):
        if stored.status != status or stored.stage != WAITING:
            raise NotWaiting(stored.status)
        stored.stage = started

    try:
        imports.update_job(job_id, mark)
    except (NotWaiting, RowNotFound):
        return None
    return imports.get_job(job_id)


def stage_candidates(
    job, meta, raw, panels, area_names, image_problems=None, warnings=(), v2=False, pages=(), picture_notes=None
):
    """Validate the questions (import format), find matches, store one row per candidate and leave the job in review."""
    areas = exam_areas(job, meta, area_names, raw)
    if areas is None:
        return fail(job.id, f"The exam {job.exam} no longer exists.")
    with tracing.span("certprepper.stage.areas", job=job.id):
        suggested = area_stage.fill_missing([area["name"] for area in areas], raw)
    candidates = json_format.translate(raw, areas, panels, v2)
    for position, name in suggested.items():
        candidates[position].issues.append(area_stage.NOTE.format(name=name))
    for candidate, found in zip(candidates, pages):
        candidate.pages = found
    for index, note in (picture_notes or {}).items():
        candidates[index].issues.append(note)
    for index, message in (image_problems or {}).items():
        candidates[index].errors["images"] = message
        candidates[index].cleaned = None
    with tracing.span("certprepper.stage.completeness", job=job.id):
        gaps = completeness.check(candidates)
    for index, reason in gaps.items():
        candidates[index].check = reason
        candidates[index].issues.append(completeness.NOTE.format(reason=reason))
    with tracing.span("certprepper.stage.panel_rescue", job=job.id):
        panel_rescue.rescue(job, candidates, panels)
    matches = None if job.no_match else find_matches(job, candidates)
    if job.only_new and matches is None:  # without the check every question would count as new
        return fail(job.id, "The duplicate check was not available, so nothing was added; start the import again.")
    if not job.no_match:
        note_known_panels(job, candidates)
    twins = {} if job.no_match else find_twins(job, candidates)
    imports.save_items(
        [
            item_of(
                job.id,
                candidate,
                matches[position] if matches else [],
                twins.get(position),
                job.only_new,
                job.auto_approve,
            )
            for position, candidate in enumerate(candidates)
        ]
    )
    counts = imports.summary(job.id)

    def finish(stored):
        stored.status, stored.counts, stored.stage = "review", counts, ""
        stored.warnings = list(warnings) + (
            [] if matches is not None or job.no_match or not stored.exam else ["Duplicate check was not available."]
        )
        if stored.exam and job.mode == "replace" and area_names:
            stored.replace_areas = [area["name"] for area in areas]
        if not stored.exam:
            stored.new_exam = {
                **{key: value for key, value in meta.items() if key not in ("provider", "provider_name")},
                **stored.new_exam,
                "areas": [area["name"] for area in areas],
            }

    imports.update_job(job.id, finish)


def purge(job_id):
    """Worker entry for a deleted import: its files first, then its rows, so an interrupted run can be repeated."""
    files.delete_prefix("imports", f"{job_id}/")
    files.discard_upload("imports", source_name(job_id))
    imports.delete_job(job_id)


def download(job_id, path):
    """Copies the job's source blob to `path` without holding it in memory; False when it is missing."""
    opened = files.open_stream("imports", source_name(job_id))
    if opened is None:
        return False
    with open(path, "wb") as target:
        for chunk in opened[0]:
            target.write(chunk)
    return True


def process_document(job_id):
    """Read the job's source, stage candidates and images and leave the job in review (or failed with the reason)."""
    job = claim(job_id)
    if job is None:
        return
    if job.kind == "pdf":
        from exams.imports.pdf import job as pdf_job

        return pdf_job.process_pdf(job)
    handle, path = tempfile.mkstemp(suffix=".upload")
    os.close(handle)
    found_files = None
    try:
        if not download(job_id, path):
            return fail(job_id, "The uploaded file is missing.")
        try:
            document, found_files = archive.read_upload(path)
            meta, panels, area_names, raw = json_format.read_document(document)
        except ValidationError as error:
            return fail(job_id, message_of(error))
        # the images are read one by one from the archive and saved at once, so a big ZIP never sits in memory
        store = lambda name, content: files.put(
            "imports", f"{job_id}/images/{name}", content, CONTENT_TYPES[name.rsplit(".", 1)[1]]
        )
        raw, panels, _, image_problems = images.rewrite_all(raw, panels, found_files, image_prefix(job_id), put=store)
    finally:
        if hasattr(found_files, "close"):
            found_files.close()
        os.unlink(path)
    from exams.ai import image_text

    imports.set_progress(job_id, "Reading the pictures")
    with tracing.span("certprepper.stage.pictures", job=job_id):
        notes, unread = image_text.read_pictures(
            job_id,
            raw,
            on_progress=state.progress_every(job_id, "Reading the pictures"),
        )
    warnings = [f"{unread} pictures could not be checked for text and stay pictures."] if unread else []
    stage_candidates(
        job,
        meta,
        raw,
        panels,
        area_names,
        image_problems,
        warnings=warnings,
        v2=json_format.is_v2(document),
        picture_notes=notes,
    )


def note_known_panels(job, candidates):
    """Tells the reviewer which candidates come with a case study or scenario the exam already has:
    that one is used when they are added.
    """
    if not job.exam:
        return
    known = panel_match.known_panels(job.exam)
    for candidate in candidates:
        same = (
            panel_match.find(known, panel_text(candidate.data.get("new_panel")))
            if candidate.data.get("new_panel")
            else None
        )
        if same:
            candidate.issues.append(
                f"Its {same.kind.replace('_', ' ')} matches the existing “{same.title}”; that one is used instead of adding a copy."
            )


def find_twins(job, candidates):
    """{position: (earlier position, score)} of the candidates that repeat an earlier one of the same
    file; empty when the check is unavailable.
    """
    try:
        return duplicates.within_file([None if candidate.errors else candidate.data for candidate in candidates])
    except BudgetExhausted:
        raise
    except EmbeddingUnavailable as error:
        logger.warning("Duplicate check inside import %s failed: %r", job.id, error)
        return {}


def find_matches(job, candidates):
    """Closest questions per candidate for an existing exam; None when there is no exam to compare with
    or detection is unavailable.
    """
    if not job.exam:
        return None
    valid = [candidate for candidate in candidates if not candidate.errors]
    exam_panels = [panel_text(panel) for panel in panel_store.list_panels(job.exam)]
    own_panels = [panel_text(candidate.data.get("new_panel")) for candidate in candidates]
    try:
        found = duplicates.closest(
            job.exam, [candidate.data for candidate in valid], case_studies=exam_panels + own_panels
        )
    except BudgetExhausted:
        raise
    except EmbeddingUnavailable as error:
        logger.warning("Duplicate check of import %s failed: %r", job.id, error)
        return None
    if found is None:
        return None
    by_index = {candidate.index: matches for candidate, matches in zip(valid, found)}
    return [by_index.get(candidate.index, []) for candidate in candidates]


def shrunk(data):
    """The draft itself, or for an invalid one of absurd size a short stand-in, so one bad question
    cannot fail the whole job.
    """
    if len(json.dumps(data, default=str)) <= MAX_DRAFT_CHARS:
        return data
    return {"type": data.get("type"), "stem": str(data.get("stem"))[:2000], "area_id": data.get("area_id")}


def item_of(job_id, candidate, matches, twin=None, only_new=False, keep_for_review=False):
    """`twin` is (position, score) of an earlier candidate of the same file that this one repeats; with `only_new`
    a duplicate of a question the exam has (or of an earlier one of the file) is skipped.
    """
    data = {**shrunk(candidate.data), "area_id": candidate.data.get("area_id") or 0}
    top = max([match["score"] for match in matches] + ([twin[1]] if twin else []), default=0.0)
    issues = candidate.issues + (
        [f"Repeats question #{twin[0] + 1} of this file ({round(twin[1] * 100)}%)."] if twin else []
    )
    category = category_of(candidate.errors, top)
    skipped = only_new and category == "duplicate" and not candidate.check
    if skipped:
        issues = issues + [f"Already in the exam ({round(top * 100)}%): skipped."]
    return imports.ImportItem(
        job=job_id,
        index=candidate.index,
        data=data,
        area_name=candidate.area_name,
        panel_key=candidate.panel_key or "",
        source_url=candidate.source_url,
        retired=candidate.retired,
        source_number=candidate.source_number,
        pages=candidate.pages,
        errors=candidate.errors,
        check=candidate.check,
        decision="discarded" if skipped or (candidate.check and not keep_for_review) else "pending",
        issues=issues,
        twin_score=twin[1] if twin else 0.0,
        matches=matches,
        category=category,
    )
