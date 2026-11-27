"""The operations an assistant has: list exams, see an exam with the person's progress, get the next
question, check an answer.
"""

import random

from django.core import signing

from exams.assistants.mcp_data import grade as grading
from exams.assistants.mcp_data import present
from exams.core.text import plain_text
from exams.questions import scope
from exams.store import catalog, questions
from exams.store import panels as panel_store
from exams.store import progress as progress_store
from exams.store import study as study_store
from exams.store.records import STATUS_VERIFIED
from exams.study.service import is_tracking

TOKEN_SALT = "assistant-question"
TOKEN_MAX_AGE = 6 * 3600
FOCUSES = ("unanswered", "mistakes", "any")
EXAM_LIMIT = 30
EXPLANATION_CHARS = 2500


class AssistantError(Exception):
    """Something the assistant should tell the person, in plain words."""


def sign(user, exam_slug, number):
    return signing.dumps({"u": user.id, "e": exam_slug, "n": number}, salt=TOKEN_SALT)


def unsign(user, token):
    try:
        data = signing.loads(token, salt=TOKEN_SALT, max_age=TOKEN_MAX_AGE)
    except signing.BadSignature as error:
        raise AssistantError("This question has expired or is not valid. Ask for a new question.") from error
    if data["u"] != user.id:
        raise AssistantError("This question has expired or is not valid. Ask for a new question.")
    return data["e"], data["n"]


def find_exam(reference):
    """The exam named by its slug or its code (any case); retired and deleted exams do not exist for an assistant."""
    wanted = (reference or "").strip().casefold()
    for exam in catalog.list_exams():
        if not exam.is_retired and wanted in (exam.slug.casefold(), exam.code.casefold()):
            return exam
    raise AssistantError(f"There is no exam {reference!r}. Use list_exams to see what is available.")


def practisable(exam):
    """Rows of the questions that can be practised by voice or text: verified, not retired, not the reveal-only kind."""
    return [
        row
        for row in questions.scan(exam.slug, cached=True)
        if row["status"] == STATUS_VERIFIED and row["type"] != "answer_reveal"
    ]


def list_exams(user, query="", limit=EXAM_LIMIT):
    providers = {provider.slug: provider.name for provider in catalog.list_providers()}
    started = {saved.exam: len(saved.results) for saved in progress_store.list_progress(user.id)}
    words = (query or "").casefold().split()
    found = [
        exam
        for exam in catalog.list_exams()
        if not exam.is_retired
        and all(word in f"{providers.get(exam.provider, '')} {exam.code} {exam.title}".casefold() for word in words)
    ]
    found.sort(key=lambda exam: exam.code)
    shown = [
        {
            "exam": exam.code,
            "provider": providers.get(exam.provider, exam.provider),
            "title": exam.title,
            "level": exam.level or None,
            "questions": exam.counts.get("Verified", 0),
            "answered_by_you": started.get(exam.slug, 0),
        }
        for exam in found[:limit]
    ]
    return {"exams": shown, "more": max(0, len(found) - limit)}


def area_filter(exam, areas):
    if not areas:
        return None
    by_name = {area["name"].casefold(): area["id"] for area in exam.areas}
    unknown = [name for name in areas if name.casefold() not in by_name]
    if unknown:
        raise AssistantError(
            f"Unknown area {unknown[0]!r}. The areas of {exam.code} are: "
            + "; ".join(area["name"] for area in exam.areas)
            + "."
        )
    return {by_name[name.casefold()] for name in areas}


def overview(user, reference):
    """The exam's areas with what the person has answered and got right, and where they stopped."""
    exam = find_exam(reference)
    rows = practisable(exam)
    saved = progress_store.get_progress(user.id, exam.slug)
    rows_by_area = {}
    for row in rows:
        rows_by_area.setdefault(row["area_id"], []).append(row["number"])
    names = {area["id"]: area["name"] for area in exam.areas}
    areas = []
    for area_id, numbers in sorted(rows_by_area.items(), key=lambda item: names.get(item[0], "zzz")):
        done = [saved.results[str(number)] for number in numbers if str(number) in saved.results]
        areas.append(
            {
                "area": names.get(area_id, "No area"),
                "questions": len(numbers),
                "answered": len(done),
                "all_correct": sum(correct == total for correct, total in done),
            }
        )
    answered = [saved.results[str(row["number"])] for row in rows if str(row["number"]) in saved.results]
    return {
        "exam": exam.code,
        "title": exam.title,
        "questions": len(rows),
        "answered": len(answered),
        "all_correct": sum(correct == total for correct, total in answered),
        "last_question": saved.last_number or None,
        "areas": areas,
        "progress_is_saved": is_tracking(user, "practice"),
    }


def candidates(rows, saved, focus):
    results = saved.results
    if focus == "mistakes":
        return [
            row
            for row in rows
            if str(row["number"]) in results and results[str(row["number"])][0] < results[str(row["number"])][1]
        ]
    if focus == "any":
        return rows
    return [row for row in rows if str(row["number"]) not in results]


def presentation(user, exam, question):
    panel = panel_store.get_panels(exam.slug, {question.panel_id}).get(question.panel_id) if question.panel_id else None
    return present.present(question, exam, panel, sign(user, exam.slug, question.number))


def next_question(user, reference, areas=None, focus="unanswered", rng=random, avoid=None):
    """A random question of the choice the person has not answered (or got wrong, or any), shown without its answer."""
    if focus not in FOCUSES:
        raise AssistantError(f"focus must be one of {', '.join(FOCUSES)}.")
    exam = find_exam(reference)
    allowed = area_filter(exam, areas)
    rows = scope.without_hidden(practisable(exam), study_store.get_study(user.id, exam.slug))
    rows = [row for row in rows if allowed is None or row["area_id"] in allowed]
    saved = progress_store.get_progress(user.id, exam.slug)
    left = candidates(rows, saved, focus)
    if not left:
        hint = {
            "unanswered": (
                "You have answered every question here. Ask for focus 'mistakes' to repeat the ones you got wrong, "
                "or 'any' to go through them again."
            ),
            "mistakes": "You have no mistakes to repeat here.",
            "any": "There are no questions in this selection.",
        }[focus]
        return {"finished": True, "message": hint}
    others = [row for row in left if row["number"] not in (saved.last_number, avoid)] or left
    question = questions.get_question(exam.slug, rng.choice(others)["number"])
    return {"finished": False, "left_in_selection": len(left), **presentation(user, exam, question)}


def load_question(user, token):
    slug, number = unsign(user, token)
    exam = next((item for item in catalog.list_exams() if item.slug == slug), None)
    question = questions.get_question(slug, number)
    if exam is None or question is None or question.deleted_at or question.retired:
        raise AssistantError("This question is no longer available. Ask for a new question.")
    return exam, question


def repeat_question(user, token):
    exam, question = load_question(user, token)
    return presentation(user, exam, question)


def check_answer(user, token, answer):
    """Grades the answer, saves the result as progress (when the person keeps progress) and returns the
    correct answers and the explanation.
    """
    exam, question = load_question(user, token)
    result = grading.grade(question, answer)
    saved = is_tracking(user, "practice")
    if saved:
        progress_store.record_result(
            user.id, exam.slug, question.number, result["correct"], result["total"], forget_response=True
        )
    explanation = plain_text(question.explanation)[0] if question.explanation else ""
    result.update(
        {
            "all_correct": result["correct"] == result["total"],
            "explanation": explanation[:EXPLANATION_CHARS] or None,
            "progress_saved": saved,
        }
    )
    return result
