"""Reads one window of pages with the model; every result is stored, so a repeated run skips finished windows."""

import json

from exams.ai import llm
from exams.imports.pdf.schemas import EXTRACT_SHOTS, EXTRACT_SYSTEM, WINDOW_SCHEMA
from exams.store import files
from exams.store.import_files import page_blob, window_blob

SYSTEM = EXTRACT_SYSTEM + EXTRACT_SHOTS
ATTEMPTS = 2


def stored_page(job_id):
    return lambda page, kind: files.get("imports", page_blob(job_id, page, kind))


def window_parts(job_id, first, last, fetch=None):
    """The model input of a window: for each page its text layer and picture; `fetch(page, kind)` defaults
    to the pages stored for the job.
    """
    fetch = fetch or stored_page(job_id)
    parts = [llm.text_part(f"Pages in this window: {list(range(first, last + 1))}")]
    for page in range(first, last + 1):
        parts.append(llm.text_part(f"--- page {page} ---"))
        text = fetch(page, "txt")
        if text:
            parts.append(llm.text_part(text.decode(errors="replace")))
        image = fetch(page, "jpg")
        if image:
            parts.append(llm.image_part(image))
    return parts


def read_window(job_id, first, last):
    """(items, Usage) of a window; finished windows come from storage with no usage; raises
    llm.LlmError after the attempts.
    """
    stored = files.get("imports", window_blob(job_id, first, last))
    if stored is not None:
        return json.loads(stored)["items"], llm.Usage()
    answer, usage = ask_window(window_parts(job_id, first, last))
    files.put("imports", window_blob(job_id, first, last), json.dumps(answer).encode(), "application/json")
    return answer["items"], usage


def ask_window(parts):
    """(answer, Usage) of the model for the parts of one window."""
    return llm.chat_retry(SYSTEM, parts, WINDOW_SCHEMA, tries=ATTEMPTS, use="pdf", effort="low")
