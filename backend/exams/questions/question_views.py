from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.identity import ServiceUser
from exams.accounts.permissions import Permissions
from exams.ai.similarity_text import clean, similarity_parts
from exams.catalog.lookups import load_exam
from exams.catalog.serializers import NO_AREA, NO_CONTEXT
from exams.core.inputs import body, parse_int
from exams.core.pagination import paginate
from exams.questions import scope
from exams.questions.lookups import (
    exam_questions,
    fetch_rows,
    load_question,
    maintained_question,
    question_response,
    verified_rows,
)
from exams.questions.params import choice, seeded
from exams.questions.problems import accepted_ids, problems_of, question_row
from exams.questions.question_validation import validate_submission
from exams.questions.retirement import MAX_REASON, set_deleted, set_retired
from exams.questions.submissions import create_submission, unverify_question, update_submission, verify_question
from exams.questions.verification import restore_previous
from exams.store import panels as panel_store
from exams.store import questions
from exams.store import study as study_store
from exams.store.records import PANEL_KINDS, QUESTION_TYPES


def area_filter(areas):
    unknown = [area for area in areas if area != NO_AREA and parse_int(area) is None]
    if unknown:
        raise ValidationError({"area": f"Unknown area {unknown}; expected area ids or {NO_AREA!r}"})
    wanted = {parse_int(area) for area in areas if area != NO_AREA} | ({0} if NO_AREA in areas else set())
    return lambda row: row["area_id"] in wanted


def context_filter(contexts):
    allowed = [*PANEL_KINDS, NO_CONTEXT]
    unknown = [context for context in contexts if context not in allowed]
    if unknown:
        raise ValidationError({"context": f"Unknown context {unknown}; expected any of {allowed}"})
    wanted = {"" if context == NO_CONTEXT else context for context in contexts}
    return lambda row: row["panel_kind"] in wanted


def type_filter(types):
    unknown = [question_type for question_type in types if question_type not in QUESTION_TYPES]
    if unknown:
        raise ValidationError({"type": f"Unknown type {unknown}; expected any of {QUESTION_TYPES}"})
    return lambda row: row["type"] in types


def retired_mode(request):
    return choice(request, "retired", questions.RETIRED_MODES, "hide")


def narrow_rows(params, rows, own=""):
    """The rows left by `verified_only` (which keeps the unverified ones `own` created) and the area, context
    and type filters of `params`.
    """
    if params.get("verified_only") == "1":
        rows = verified_rows(rows, own)
    for name, build in [("area", area_filter), ("context", context_filter), ("type", type_filter)]:
        values = params.getlist(name)
        if values:
            keep = build(values)
            rows = [row for row in rows if keep(row)]
    return rows


def asked_owner(request):
    """The username whose own unverified questions stay: the person's, or - for the PDF workers only - the one named by `owner`."""
    params = request.query_params
    if params.get("owner") and isinstance(request.user, ServiceUser):
        return params["owner"]
    return request.user.username if params.get("own_unverified") == "1" else ""


def filtered(request, slug, rows):
    return personal(request, slug, narrow_rows(request.query_params, rows, asked_owner(request)))


def personal(request, slug, rows):
    """Leaves out what this person hid for themselves (`?include_hidden=1` keeps it); `?tag=`, `?marked=` and
    `?memory=` keep what they tagged, marked or know to a degree (their own record).
    """
    params = request.query_params
    tags, marked, memory = scope.checked(params.getlist("tag"), params.getlist("marked"), params.getlist("memory"))
    shows_hidden = params.get("include_hidden") == "1"
    if shows_hidden and not scope.is_personal(tags, marked, memory):
        return rows
    saved = study_store.get_study(request.user.id, slug)
    if not shows_hidden:
        rows = scope.without_hidden(rows, saved)
    return scope.narrow(rows, saved, tags, marked, memory) if scope.is_personal(tags, marked, memory) else rows


MAX_SEARCH_CHARS = 200


def text_filter(request, slug, rows):
    """`?q=` keeps the questions whose number is the query (`123`, `#123`) or whose text (stem,
    answers; not the explanation) contains every word of it; the stored `search` text answers it, and only questions
    without one are read from their documents.
    """
    text = request.query_params.get("q", "").strip()[:MAX_SEARCH_CHARS]
    words = clean(text).split()
    if not words:
        return rows
    digits = text.lstrip("#")
    number = parse_int(digits)
    stored = questions.search_texts(slug)
    indexed = {key: text for key, text in stored.items() if questions.is_complete(text)}
    kept = {
        row["number"] for row in rows if row["number"] == number or matches(indexed.get((slug, row["number"])), words)
    }
    unknown = [row for row in rows if row["number"] not in kept and indexed.get((slug, row["number"])) is None]
    for row, question in fetch_rows(slug, unknown) if unknown else ():
        haystack = clean(
            " ".join([question.stem, *similarity_parts(question.type, "", question.answer_text, question.payload)[1:]])
        )
        if all(word in haystack for word in words):
            kept.add(row["number"])
    return [row for row in rows if row["number"] in kept]


def matches(text, words):
    return text is not None and all(word in text for word in words)


MAX_ONLY = 10


def only_filter(request, rows):
    """`?only=3,7,12` keeps just those question numbers (at most 10), so a screen can load a few at a time."""
    text = request.query_params.get("only")
    if text is None:
        return rows
    parts = text.split(",")
    wanted = {parse_int(part) for part in parts}
    if len(parts) > MAX_ONLY or None in wanted:
        raise ValidationError({"only": f"Send up to {MAX_ONLY} question numbers separated by commas."})
    return [row for row in rows if row["number"] in wanted]


class ExamQuestionList(APIView):
    """`?numbers=1` adds `numbers`, the numbers of every match in list order, for screens that load the questions later."""

    def get(self, request, slug):
        exam = load_exam(slug)
        rows = seeded(
            request,
            text_filter(
                request,
                slug,
                filtered(request, slug, questions.scan(slug, retired=retired_mode(request), cached=True)),
            ),
        )
        envelope, page_rows = paginate(request, only_filter(request, rows))
        if request.query_params.get("numbers") == "1":
            envelope["numbers"] = [row["number"] for row in rows]
        found = exam_questions(exam, [row["number"] for row in page_rows], Permissions(request.user))
        return Response({**envelope, "results": list(found.values())})

    def post(self, request, slug):
        exam = load_exam(slug)
        cleaned = validate_submission(exam, panel_store.list_panel_summaries(slug), request.data)
        question = create_submission(exam, cleaned, request.user)
        return question_response(question, exam, Permissions(request.user), status=201)


class QuestionDetail(APIView):
    def get(self, request, pk):
        question, exam = load_question(pk)
        return question_response(question, exam, Permissions(request.user))

    def patch(self, request, pk):
        question, exam = load_question(pk, request)
        permissions = Permissions(request.user)
        if not permissions.can_edit_question(question):
            raise PermissionDenied(
                "You can edit your own unverified questions, or any question of an exam you maintain."
            )
        cleaned = validate_submission(exam, panel_store.list_panel_summaries(exam.slug), request.data)
        update_submission(question, exam, cleaned, request.user)
        return question_response(question, exam, permissions)

    def delete(self, request, pk):
        question, _, _ = maintained_question(request, pk, "Only maintainers of this exam can delete questions.")
        set_deleted(question, request.user, True)
        return Response(status=204)


class QuestionVerify(APIView):
    def post(self, request, pk):
        question, exam, permissions = maintained_question(
            request, pk, "Only maintainers of this exam can verify questions."
        )
        verify_question(question, request.user)
        return question_response(question, exam, permissions)


class QuestionUnverify(APIView):
    def post(self, request, pk):
        question, exam, permissions = maintained_question(
            request, pk, "Only maintainers of this exam can set a question to unverified."
        )
        unverify_question(question)
        return question_response(question, exam, permissions)


class QuestionRestore(APIView):
    """Maintainers put back the version a question had before the verifier changed it."""

    def post(self, request, pk):
        question, exam, permissions = maintained_question(
            request, pk, "Only maintainers of this exam can restore questions."
        )
        if not question.previous:
            raise ValidationError({"previous": "This question has no earlier version to restore."})
        if question.updated_by != "verifier":
            raise ValidationError(
                {"previous": "Someone edited this question after the verifier, so it cannot be restored."}
            )
        restore_previous(question)
        return question_response(question, exam, permissions)


class QuestionAccept(APIView):
    """Maintainers accept (or reopen) a problem, e.g. a reveal-only answer that stays as it is, without
    touching review status or PDFs.
    """

    def post(self, request, pk):
        question, exam, permissions = maintained_question(
            request, pk, "Only maintainers of this exam can accept problems."
        )
        data = body(request)
        problem, accepted = data.get("problem"), data.get("accepted")
        present = {item["id"] for item in problems_of(question_row(question))}
        if not isinstance(problem, str) or problem not in present:
            raise ValidationError(
                {"problem": f"This question has no such problem; it has {sorted(present) or 'none'}."}
            )
        if type(accepted) is not bool:
            raise ValidationError({"accepted": "Must be true or false."})
        ids = accepted_ids(question.accepted)
        ids = ids | {problem} if accepted else ids - {problem}
        question.accepted = ",".join(sorted(ids))
        questions.save_question(question)
        return question_response(question, exam, permissions, extra={"problems": problems_of(question_row(question))})


class QuestionRetire(APIView):
    def post(self, request, pk):
        question, exam, permissions = maintained_question(
            request, pk, "Only maintainers of this exam can retire questions."
        )
        data = body(request)
        retired, reason = data.get("retired"), data.get("reason", "")
        if type(retired) is not bool:
            raise ValidationError({"retired": "Must be true or false."})
        if not isinstance(reason, str) or len(reason) > MAX_REASON:
            raise ValidationError({"reason": f"Send text of at most {MAX_REASON} characters."})
        set_retired(question, request.user, retired, reason)
        return question_response(question, exam, permissions)
