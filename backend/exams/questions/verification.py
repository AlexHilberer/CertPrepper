"""Prepares what the verifier agent is asked and stores what it answers; a proposed correction is applied and left for an admin to review."""

import json

from exams.ai import embeddings, image_text
from exams.core.images import CONTENT_TYPES
from exams.questions.lookups import fetch_rows
from exams.questions.saving import commit_question
from exams.store import checks, files, questions
from exams.store.clients import queue
from exams.store.records import STATUS_UNVERIFIED, QuestionCheck, now_iso

QUEUE = "verify-requests"
SOURCES = {"microsoft": "Microsoft Learn"}  # provider slug -> the documentation source its exams are checked against
VERDICTS = (
    "ok",
    "outdated",
    "answer_differs",
    "ambiguous",
    "inconclusive",
    "failed",
)  # failed: the agent could not run
MAX_SOURCES = 6
MAX_TEXT = 4000
MAX_PROPOSED = 20000
CHANGING = ("outdated", "answer_differs", "ambiguous")  # verdicts whose proposed correction is applied
MAX_PICTURES = 4
MAX_PICTURE_BYTES = 4_000_000


def request_text(exam, question):
    """The JSON text the agent receives for one question."""
    return json.dumps(
        {
            "exam": exam.code,
            "title": exam.title,
            "provider": exam.provider,
            "number": question.number,
            "type": question.type,
            "stem": question.stem,
            "payload": question.payload,
            "stored_answer": question.answer_text,
            "stored_explanation": question.explanation,
        },
        ensure_ascii=False,
    )


def pictures(question):
    """[(bytes, media type)] of the question's pictures in order, so the model sees its exhibits; a missing
    or huge picture is left out and there are at most a few.
    """
    found = []
    for link in image_text.links_of(question):
        container, name = image_text.location(link)
        data = files.get(container, name)
        media = CONTENT_TYPES.get(name.rsplit(".", 1)[-1].lower())
        if data and media and len(data) <= MAX_PICTURE_BYTES:
            found.append((data, media))
        if len(found) == MAX_PICTURES:
            break
    return found


def normalize(raw):
    """A verdict the agent returned, made safe to store: a known verdict (it needs a source to say more than
    inconclusive), at most a few sources and a confidence between 0 and 1.
    """
    sources = [
        {key: str(item.get(key, ""))[:MAX_TEXT] for key in ("url", "title", "quote")}
        for item in (raw.get("sources") or [])
        if isinstance(item, dict) and item.get("url")
    ][:MAX_SOURCES]
    verdict = raw.get("verdict") if raw.get("verdict") in VERDICTS else "inconclusive"
    if not sources and verdict not in ("ok", "failed"):
        verdict = "inconclusive"
    try:
        confidence = min(max(float(raw.get("confidence", 0)), 0.0), 1.0)
    except (TypeError, ValueError):
        confidence = 0.0
    return {
        "verdict": verdict,
        "proposed_answer": str(raw.get("proposed_answer") or "")[:MAX_TEXT],
        "explanation": str(raw.get("explanation") or "")[:MAX_TEXT],
        "sources": sources,
        "confidence": confidence,
    }


def proposal_of(question, raw):
    """The change the verifier proposes, as {stem, explanation, answers (choice labels)}; {} when it proposes
    nothing usable. Only text and the correct choices of a multiple-choice question can change.
    """
    change = {}
    for field_name, key in (("stem", "corrected_stem"), ("explanation", "corrected_explanation")):
        text = str(raw.get(key) or "").strip()
        if text and text != getattr(question, field_name) and len(text) <= MAX_PROPOSED:
            change[field_name] = text
    wanted = raw.get("corrected_answers")
    if question.type == "multiple_choice" and isinstance(wanted, list) and wanted:
        labels_by_text = {
            str(choice["text"]).strip(): choice["label"] for choice in question.payload.get("choices", [])
        }
        texts = [str(text).strip() for text in wanted]
        if all(text in labels_by_text for text in texts):
            labels = sorted({labels_by_text[text] for text in texts})
            if labels != sorted(question.payload.get("answers", [])):
                change["answers"] = labels
    return change


def apply_proposal(question, change, reason, run_id):
    """Put the verifier's change on the question: it becomes unverified and keeps the version it had before
    (an earlier one that nobody has reviewed yet is kept instead).
    """
    if not question.previous:
        question.previous = {
            "type": question.type,
            "stem": question.stem,
            "explanation": question.explanation,
            "answer_text": question.answer_text,
            "payload": question.payload,
            "status": question.status,
            "verified_by": question.verified_by,
            "verified_at": question.verified_at,
            "by": "verifier",
            "at": now_iso(),
            "reason": reason[:MAX_TEXT],
            "run_id": run_id,
        }
    question.stem = change.get("stem", question.stem)
    question.explanation = change.get("explanation", question.explanation)
    if "answers" in change:
        question.payload = {**question.payload, "answers": change["answers"]}
    question.status, question.verified_by, question.verified_at = STATUS_UNVERIFIED, "", ""
    question.updated_by, question.updated_at = "verifier", now_iso()
    commit_question(question, embed=True)


def restore_previous(question):
    """Back to the version before the verifier's change."""
    old = question.previous
    question.type, question.stem, question.explanation = old["type"], old["stem"], old["explanation"]
    question.answer_text, question.payload = old["answer_text"], old["payload"]
    question.status, question.verified_by, question.verified_at = old["status"], old["verified_by"], old["verified_at"]
    question.previous = {}
    commit_question(question, embed=True)


def save_result(question, raw, run_id, model, seconds, may_apply=True):
    data = normalize(raw)
    change = proposal_of(question, raw) if may_apply and data["verdict"] in CHANGING else {}
    if change:
        apply_proposal(question, change, data["explanation"], run_id)
    record = QuestionCheck(
        exam=question.exam,
        number=question.number,
        model=model,
        run_id=run_id,
        seconds=round(float(seconds), 2),
        text_hash=embeddings.digest_of(question),
        checked_at=now_iso(),
        applied=bool(change),
        **data,
    )
    checks.save_check(record)
    return record


def pending(exam_slug, limit=0, stored=None, rows=None):
    """Numbers of the live questions that have no current check (a failed one does not count), in order; the
    stored checks and live light rows may be passed in when the caller already has them.
    """
    stored = checks.list_checks(exam_slug) if stored is None else stored
    done = {check.number: check.text_hash for check in stored if check.verdict != "failed"}
    found = []
    if rows is None:
        rows = [row for row in questions.scan(exam_slug) if not row["retired"]]
    for _, question in fetch_rows(exam_slug, rows):
        if done.get(question.number) != embeddings.digest_of(question):
            found.append(question.number)
    found.sort()
    return found[:limit] if limit else found


def checkable(exam):
    return exam.provider in SOURCES


def enqueue(exam_slug, numbers):
    queue(QUEUE).send(json.dumps({"exam": exam_slug, "numbers": list(numbers)}))


def check_data(check, question=None):
    """A stored check for the API; with the question, `stale` says it changed since it was checked."""
    data = {
        "verdict": check.verdict,
        "proposed_answer": check.proposed_answer,
        "explanation": check.explanation,
        "sources": check.sources,
        "confidence": check.confidence,
        "checked_at": check.checked_at,
        "model": check.model,
        "applied": check.applied,
    }
    if question is not None:
        data["stale"] = check.text_hash != embeddings.digest_of(question)
    return data
