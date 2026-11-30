from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.permissions import Permissions, require_admin, require_maintainer
from exams.catalog.lookups import load_exam
from exams.core.inputs import body, is_whole
from exams.questions import verification
from exams.questions.lookups import load_question, maintained_question
from exams.store import checks, questions

FINDINGS = ("outdated", "answer_differs", "ambiguous")


def exam_for(slug, permissions):
    exam = load_exam(slug)
    require_maintainer(permissions, exam.slug, "Only maintainers of this exam can run checks.")
    return exam


def require_checkable(exam):
    if not verification.checkable(exam):
        raise ValidationError({"exam": "No documentation source is set up for this provider yet."})


class QuestionCheck(APIView):
    """The stored check of one question (GET, maintainers), or a request for a new one (POST, admins)."""

    def get(self, request, pk):
        question, exam, _ = maintained_question(request, pk, "Only maintainers of this exam can see checks.")
        stored = checks.get_check(exam.slug, question.number)
        return Response(
            {
                "checkable": verification.checkable(exam),
                "check": verification.check_data(stored, question) if stored else None,
            }
        )

    def post(self, request, pk):
        require_admin(request)
        question, exam = load_question(pk)
        require_checkable(exam)
        verification.enqueue(exam.slug, [question.number])
        return Response({"queued": 1}, status=202)


def exam_checks(exam, stored=None, rows=None):
    """What the checks of an exam found; `stored` (its checks) and `rows` (its live light rows) may be passed in."""
    found = checks.list_checks(exam.slug) if stored is None else stored
    if rows is None:
        rows = [row for row in questions.scan(exam.slug) if not row["retired"]]
    pending = set(verification.pending(exam.slug, stored=found, rows=rows))
    current = {
        row["number"] for row in rows
    } - pending  # the same rule a run follows: failed, stale and missing are pending
    summary = {}
    for check in found:
        if check.number in current:
            summary[check.verdict] = summary.get(check.verdict, 0) + 1
    return {
        "checkable": verification.checkable(exam),
        "checked": len(current),
        "pending": len(pending),
        "summary": summary,
        "findings": [
            {"number": check.number, **verification.check_data(check)} for check in found if check.verdict in FINDINGS
        ],
    }


class ExamChecks(APIView):
    """What the checks of an exam found (GET, maintainers), or a request to check its unchecked questions (POST, admins)."""

    def get(self, request, slug):
        exam = exam_for(slug, Permissions(request.user))
        return Response(exam_checks(exam))

    def post(self, request, slug):
        require_admin(request)
        exam = exam_for(slug, Permissions(request.user))
        require_checkable(exam)
        limit = body(request).get("limit")
        if limit is not None and (not is_whole(limit) or limit < 0):
            raise ValidationError({"limit": "Send a whole number of questions, or leave it out."})
        numbers = verification.pending(exam.slug, limit or 0)
        if numbers:
            verification.enqueue(exam.slug, numbers)
        return Response({"queued": len(numbers)}, status=202 if numbers else 200)
