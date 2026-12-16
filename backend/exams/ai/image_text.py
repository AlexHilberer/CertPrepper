"""Turns the pictures of existing questions that are only text (tables, code, messages) into Markdown,
conservatively; every change keeps the original so it can be reverted.
"""

import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from exams.ai import auth, connection, embeddings, llm
from exams.ai.links import link_location
from exams.ai.prompt_text import prompt
from exams.ai.schema import STR, strict
from exams.store import files, lifecycle, questions

LINK = re.compile(r"!\[([^\]]{0,300})\]\(((?:/api/media/|/api/uploads/|/api/imports/[^/\s)]+/images/)[^)\s\[]{1,2000})\)")
KINDS = {"table", "code", "text"}
MIN_CONFIDENCE = 0.9
MAX_CHARS = 8000
SCHEMA = strict(
    {
        "convertible": {"type": "boolean"},
        "kind": {"type": "string", "enum": ["table", "code", "text", "other"]},
        "markdown": STR,
        "confidence": {"type": "number"},
    }
)
SYSTEM = prompt("image_text_system")
FIELDS = ("stem", "explanation", "answer_text")
CACHE = "imagetext/results"
BACKUP = "imagetext/originals"


def location(link):
    """(container key, blob name) of an image link."""
    return link_location(link) or ("uploads", link)


def table_is_sound(markdown):
    """Every table row has as many cells as the header (outside code fences)."""
    rows = [line for line in markdown.splitlines() if line.strip().startswith("|")]
    widths = {len(line.strip().strip("|").split("|")) for line in rows}
    return len(widths) <= 1 and (not rows or len(rows) >= 2)


def acceptable(result):
    markdown = result["markdown"].strip()
    return bool(
        result["convertible"]
        and result["kind"] in KINDS
        and markdown
        and len(markdown) <= MAX_CHARS
        and result["confidence"] >= MIN_CONFIDENCE
        and (result["kind"] != "table" or table_is_sound(markdown))
    )


def transcribe(link):
    """(result, Usage) for one image; results are cached by the image's content so a repeated run costs
    nothing. None when the image is missing.
    """
    container, name = location(link)
    data = files.get(container, name)
    if data is None:
        return None, llm.Usage()
    key = f"{CACHE}/{hashlib.sha1(data).hexdigest()}.json"
    stored = files.get("imports", key)
    if stored is not None:
        return json.loads(stored), llm.Usage()
    result, usage = llm.chat(
        SYSTEM,
        [llm.text_part("Picture:"), llm.image_part(data)],
        SCHEMA,
        use="pdf",
        effort="medium",
    )
    files.put("imports", key, json.dumps(result).encode(), "application/json")
    return result, usage


def links_of(question):
    return list(
        dict.fromkeys(match.group(2) for field in FIELDS for match in LINK.finditer(getattr(question, field) or ""))
    )


def replace_links(text, replacements):
    def swap(match):
        markdown = replacements.get(match.group(2))
        return f"\n\n{markdown}\n\n" if markdown else match.group(0)

    return re.sub(r"\n{3,}", "\n\n", LINK.sub(swap, text or "")).strip()


def convert_question(question, results):
    """Replaces the converted pictures in stem, explanation and answer text; returns the links replaced
    (empty: unchanged). `results` maps link to the model's answer.
    """
    replacements = {
        link: result["markdown"].strip() for link, result in results.items() if result and acceptable(result)
    }
    if not replacements:
        return []
    done = [link for link in links_of(question) if link in replacements]
    originals = {field: getattr(question, field) for field in FIELDS}
    for field in FIELDS:
        setattr(question, field, replace_links(getattr(question, field), replacements))
    files.put(
        "imports",
        f"{BACKUP}/{question.exam}/{question.number}.json",
        json.dumps({"fields": originals, "links": done}).encode(),
        "application/json",
    )
    return done


def revert_question(question):
    """Puts the original text back (the pictures were never deleted); False when nothing was converted."""
    stored = files.get("imports", f"{BACKUP}/{question.exam}/{question.number}.json")
    if stored is None:
        return False
    for field, text in json.loads(stored)["fields"].items():
        setattr(question, field, text)
    return True


def run(exam_slug, limit=None, dry_run=False, workers=6, report=print):
    """Converts the pictures of one exam's questions; returns counts. Verified status is kept and a
    question changed meanwhile is skipped.
    """
    rows = questions.scan(exam_slug, retired="show")
    candidates = [
        question
        for question in questions.fetch((exam_slug, row["number"]) for row in rows).values()
        if links_of(question)
    ]
    candidates.sort(key=lambda question: question.number)
    candidates = candidates[:limit] if limit else candidates
    counts = {
        "questions": len(candidates),
        "converted": 0,
        "images": 0,
        "converted_images": 0,
        "kept": 0,
        "failed": 0,
        "conflicts": 0,
    }
    links = list(dict.fromkeys(link for question in candidates for link in links_of(question)))

    def work(link):
        try:
            return transcribe(link)[0]
        except llm.LlmError as error:
            report(f"{exam_slug}: {link}: {error}")
            return "failed"

    with ThreadPoolExecutor(workers) as pool:
        found = dict(zip(links, pool.map(work, links)))
    for question in candidates:
        before = links_of(question)
        results = {link: found[link] for link in before if found[link] not in (None, "failed")}
        counts["images"] += len(before)
        counts["failed"] += sum(1 for link in before if found[link] == "failed")
        changed = (
            [link for link, result in results.items() if acceptable(result)]
            if dry_run
            else convert_question(question, results)
        )
        counts["converted_images"] += len(changed)
        counts["kept"] += len(before) - len(changed)
        if not changed:
            continue
        counts["converted"] += 1
        report(f"{exam_slug} #{question.number}: {len(changed)} of {len(before)} pictures became text")
        if dry_run:
            continue
        try:
            questions.save_question(question)
        except questions.QuestionChanged:
            counts["conflicts"] += 1
            continue
    if counts["converted"] and not dry_run:
        lifecycle.recount(exam_slug)
        embeddings.refresh_exam(exam_slug)  # one batched pass, not a queue message per question
    return counts


RAW_TEXT_KEYS = ("stem", "text", "explanation", "answer", "answerText", "answer_text")


def model_is_ready():
    conn = connection.for_use("pdf")
    return bool(
        conn.endpoint and (auth.is_configured(conn) or (conn.endpoint == llm.FAKE and llm.FAKE_HANDLER is not None))
    )


def read_pictures(job_id, raw_questions, workers=6, on_progress=lambda done, total: None):
    """Turns text-only pictures of an import file's questions (already staged in the job) into
    Markdown, in place; returns ({question index: note}, number of pictures the model could not be
    asked about).
    """
    if not model_is_ready():
        return {}, 0
    links = list(
        dict.fromkeys(
            match.group(2)
            for raw in raw_questions
            if isinstance(raw, dict)
            for key in RAW_TEXT_KEYS
            for match in LINK.finditer(raw[key] if isinstance(raw.get(key), str) else "")
        )
    )
    if not links:
        return {}, 0

    finished, lock = [], threading.Lock()

    def work(link):
        try:
            return transcribe(link)[0]
        except llm.LlmError:
            return "failed"
        finally:
            with lock:  # one writer at a time: the job row is updated per picture
                finished.append(link)
                on_progress(len(finished), len(links))

    with ThreadPoolExecutor(workers) as pool:
        found = dict(zip(links, pool.map(work, links)))
    replacements = {
        link: result["markdown"].strip()
        for link, result in found.items()
        if result not in (None, "failed") and acceptable(result)
    }
    notes = {}
    for index, raw in enumerate(raw_questions):
        if not isinstance(raw, dict):
            continue
        used = set()
        for key in RAW_TEXT_KEYS:
            if isinstance(raw.get(key), str):
                used |= {match.group(2) for match in LINK.finditer(raw[key])} & replacements.keys()
                raw[key] = replace_links(raw[key], replacements)
        if used:
            notes[index] = (
                f"{len(used)} picture{'s were' if len(used) > 1 else ' was'} read as text; check the text against the picture in the file."
            )
    return notes, sum(1 for result in found.values() if result == "failed")
