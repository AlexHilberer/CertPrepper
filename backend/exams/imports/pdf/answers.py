"""Looks up the answer of a question whose answer was not on the pages it was read from (it is printed
a page or more later).
"""

import hashlib
import json

from config.system_config import setting
from exams.ai import llm
from exams.imports.pdf.extract import window_parts
from exams.imports.pdf.schemas import ANSWER_SCHEMA, ANSWER_SYSTEM
from exams.imports.pdf.stitch import fill_answers, has_answer, pages_of
from exams.store import files

LOOKAHEAD = setting("pdf", "answer_lookahead_pages")
STEP = setting("pdf", "answer_lookahead_step")
LOOKBEHIND = setting("pdf", "answer_lookbehind_pages")
MAX_PAGES = setting("pdf", "answer_lookup_max_pages")
ATTEMPTS = 2


def needs_answer(question):
    """A question with options but no answer, whose answer is not a picture."""
    return (
        bool(question["options"])
        and not has_answer(question)
        and not any(figure["role"] == "answer" for figure in question["figures"])
    )


def page_range(question, page_count, ahead, behind=0):
    """(first, last) pages to read: the question's own pages, `behind` pages before and `ahead` after
    them, at most MAX_PAGES (the far end after the question is cut first); None without a known
    page.
    """
    own = [page for page in sorted(pages_of(question)) if 1 <= page <= page_count]
    if not own:
        return None
    first, last = max(1, own[0] - behind), min(page_count, own[-1] + ahead)
    return first, max(own[-1], min(last, first + MAX_PAGES - 1))


def answer_blob(job_id, question):
    topic = hashlib.sha1(question["topic"].strip().lower().encode()).hexdigest()[:8]
    return f"{job_id}/answers/{topic}-{question['number']}.json"


def ask(job_id, question, first, last):
    """(result, Usage) of one lookup call over the pages first..last; raises llm.LlmError after the attempts."""
    parts = window_parts(job_id, first, last) + [
        llm.text_part(
            f"Find the answer printed for question number {question['number']}. The question begins:\n{question['stem'][:300]}"
        )
    ]
    return llm.chat_retry(
        ANSWER_SYSTEM,
        parts,
        ANSWER_SCHEMA,
        tries=ATTEMPTS,
        use="assistant",
        effort="low",
    )


def look_up(job_id, question, page_count):
    """(result, Usage); starts a few pages after the question and, while the model says the answer may
    be further on (or before), looks further (up to LOOKAHEAD after and LOOKBEHIND before); a stored
    result is reused; raises llm.LlmError.
    """
    stored = files.get("imports", answer_blob(job_id, question))
    if stored is not None:
        return json.loads(stored), llm.Usage()
    usage, ahead, behind, seen = llm.Usage(), STEP, 0, None
    while True:
        window = page_range(question, page_count, ahead, behind)
        answer, used = ask(job_id, question, *window)
        usage.add(used)
        more = answer["needs_more_pages"] and ahead < LOOKAHEAD and window[1] < page_count
        earlier = answer["needs_earlier_pages"] and behind < LOOKBEHIND and window[0] > 1
        if answer["found"] or not (more or earlier) or window == seen:
            break
        seen = window
        ahead, behind = (
            (min(LOOKAHEAD, ahead + STEP) if more else ahead),
            (min(LOOKBEHIND, behind + STEP) if earlier else behind),
        )
    files.put("imports", answer_blob(job_id, question), json.dumps(answer).encode(), "application/json")
    return answer, usage


def apply_answer(question, result, page_count):
    """Fills the answer fields the question lacks from the lookup and notes where the answer was, or
    that none was found.
    """
    answered = result["found"] and (result["answer_site"] or result["answer_community"])
    if not answered:
        question["issues"] = question["issues"] + ["No answer was found in the PDF."]
        return
    found_on = [page for page in result["pages"] if 1 <= page <= page_count]
    fill_answers(question, {**result, "pages": found_on, "figures": []})
    if found_on:
        question["issues"] = question["issues"] + [
            f"The answer was read from page {', '.join(map(str, sorted(found_on)))}, after the question."
        ]
