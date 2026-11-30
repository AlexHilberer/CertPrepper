from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.permissions import Permissions, require_admin
from exams.core.inputs import body, parse_int
from exams.questions import verification
from exams.questions.browse import MAX_SELECTED
from exams.questions.lookups import maintained_by_slug
from exams.store import checks, questions
from exams.store.records import now_iso


def checkable_exams(permissions):
    """The exams the user maintains whose provider has a documentation source, by slug."""
    exams = maintained_by_slug(permissions, "Only maintainers can see checks.")
    return {slug: exam for slug, exam in exams.items() if verification.checkable(exam)}


def split_ids(ids, exams):
    """{exam slug: sorted numbers} for ids like `az-900.12` of known exams."""
    found = {}
    for question_id in ids:
        slug, _, number = str(question_id).rpartition(".")
        value = parse_int(number)
        if slug in exams and value is not None:
            found.setdefault(slug, set()).add(value)
    return {slug: sorted(numbers) for slug, numbers in found.items()}


class CheckSelected(APIView):
    """Queues checks for chosen questions, even ones checked before (admins; `questions` are ids like `az-900.12`),
    and counts how many of them have a check newer than `since` (GET, with `questions` comma separated).
    """

    def post(self, request):
        require_admin(request)
        permissions = Permissions(request.user)
        exams = checkable_exams(permissions)
        ids = body(request).get("questions")
        if not isinstance(ids, list) or not all(isinstance(item, str) for item in ids):
            raise ValidationError({"questions": "Send a list of question ids."})
        queued = 0
        for slug, numbers in split_ids(ids[:MAX_SELECTED], exams).items():
            known = {row["number"] for row in questions.scan(slug)}
            numbers = [number for number in numbers if number in known]
            if numbers:
                verification.enqueue(slug, numbers)
                queued += len(numbers)
        return Response({"queued": queued, "since": now_iso()}, status=202 if queued else 200)

    def get(self, request):
        exams = checkable_exams(Permissions(request.user))
        since = request.query_params.get("since", "")
        ids = [item for item in request.query_params.get("questions", "").split(",") if item][:MAX_SELECTED]
        done = 0
        for slug, numbers in split_ids(ids, exams).items():
            done += sum(check.number in numbers and check.checked_at >= since for check in checks.list_checks(slug))
        return Response({"checked_since": done})
