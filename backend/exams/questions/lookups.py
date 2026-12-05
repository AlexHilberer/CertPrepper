from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from exams.accounts.permissions import Permissions, require_maintainer
from exams.core.inputs import parse_int
from exams.questions.serializers import question_data, question_summary
from exams.store import catalog, questions
from exams.store import panels as panel_store
from exams.store.records import STATUS_VERIFIED


def parse_id(question_id, message="Question not found."):
    exam_slug, _, text = question_id.rpartition(".")
    number = parse_int(text)
    if not exam_slug or number is None:
        raise NotFound(message)
    return exam_slug, number


def load_question(question_id, request=None):
    """(question, exam); with `request`, an `If-Match` header says which version the person saw, and a
    save of a newer one is refused.
    """
    exam_slug, number = parse_id(question_id)
    question = questions.get_question(exam_slug, number)
    exam = catalog.get_exam(exam_slug)
    if question is None or exam is None or question.deleted_at:
        raise NotFound("Question not found.")
    if request is not None and request.headers.get("If-Match"):
        question.version = request.headers["If-Match"]
    return question, exam


def panels_for(listed):
    """{exam slug: {panel id: Panel}} for the panels these questions use (only those are read)."""
    wanted = {}
    for question in listed:
        if question.panel_id:
            wanted.setdefault(question.exam, set()).add(question.panel_id)
    return {slug: panel_store.get_panels(slug, ids) for slug, ids in wanted.items()}


def panels_of(exam_slug, listed):
    return panels_for(listed).get(exam_slug, {})


def question_view(question, exam, permissions):
    return question_data(question, exam, panels_of(exam.slug, [question]), permissions)


def question_response(question, exam, permissions, status=200, extra=None):
    return Response({**question_view(question, exam, permissions), **(extra or {})}, status=status)


def maintained_question(request, question_id, message):
    """(question, exam, permissions) of a question whose exam the user maintains."""
    question, exam = load_question(question_id, request)
    permissions = Permissions(request.user)
    require_maintainer(permissions, exam.slug, message)
    return question, exam, permissions


def maintained_by_slug(permissions, message=None):
    """{slug: exam} of the exams the user maintains; with a message, a user who maintains none is refused."""
    if message:
        permissions.require_any_maintained(message)
    return {exam.slug: exam for exam in permissions.maintained_exams()}


def exam_ref(exam):
    return {"exam_slug": exam.slug, "exam_code": exam.code, "provider_slug": exam.provider}


def exam_questions(exam, numbers, permissions):
    """{number: question data} for the numbers of this exam that exist."""
    full = questions.fetch((exam.slug, number) for number in numbers)
    panels = panels_of(exam.slug, full.values())
    return {
        number: question_data(full[(exam.slug, number)], exam, panels, permissions)
        for number in numbers
        if (exam.slug, number) in full
    }


def summaries_of(rows, exams, permissions, build):
    """Like `cards_of`, but `data` is the light `question_summary` (no payload, panels or source pages)."""
    full = questions.fetch((row["exam"], row["number"]) for row in rows)
    cards = (
        build(row, question, question_summary(question, exams[row["exam"]], permissions))
        for row in rows
        if (question := full.get((row["exam"], row["number"]))) is not None
    )
    return [card for card in cards if card is not None]


def fetch_rows(slug, rows):
    """(row, question) for the rows of one exam whose document exists; many rows are read with one partition
    query, a few with point lookups.
    """
    if len(rows) > questions.FETCH_SIZE:
        found = questions.fetch_exam(slug, [row["number"] for row in rows])
        pairs = ((row, found.get(row["number"])) for row in rows)
        yield from ((row, question) for row, question in pairs if question is not None)
        return
    found = questions.fetch((slug, row["number"]) for row in rows)
    for row in rows:
        if (question := found.get((slug, row["number"]))) is not None:
            yield row, question


def group_by_exam(rows):
    groups = {}
    for row in rows:
        groups.setdefault(row["exam"], []).append(row)
    return groups


def verified_rows(rows, own=""):
    """The verified questions, and the unverified ones `own` (a username) created."""
    return [row for row in rows if row["status"] == STATUS_VERIFIED or (own and row["created_by"] == own)]


def cards_of(rows, exams, permissions, build):
    """`build(row, question, data)` for each light row whose question exists (`data` is its API form); it
    may return None to leave the row out.
    """
    full = questions.fetch((row["exam"], row["number"]) for row in rows)
    panels = panels_for(full.values())
    cards = (
        build(row, question, question_data(question, exams[row["exam"]], panels.get(row["exam"], {}), permissions))
        for row in rows
        if (question := full.get((row["exam"], row["number"]))) is not None
    )
    return [card for card in cards if card is not None]
