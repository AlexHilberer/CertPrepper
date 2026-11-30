"""The admin's view of questions people hid for themselves: which questions are hidden by how many, to spot
problematic ones.
"""

from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from config.system_config import setting
from exams.accounts.permissions import IsAppAdmin
from exams.core.pagination import clamped_size
from exams.core.text import plain_text
from exams.store import catalog, questions
from exams.store import study as study_store
from exams.store import users as user_store

MAX_LIMIT = setting("activity", "max_limit")


def collect(exam_slug=None):
    """{(exam, number): [(username, when)]} over everybody's records, optionally of one exam."""
    names = {user.id: user.shown_name for user in user_store.list_users()}
    found = {}
    for user_id, exam, hidden in study_store.hidden_rows():
        if exam_slug and exam != exam_slug:
            continue
        for number, when in hidden.items():
            found.setdefault((exam, int(number)), []).append((names.get(user_id, "removed user"), when))
    return found


class HiddenQuestions(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def get(self, request):
        exams = {exam.slug: exam for exam in catalog.list_exams()}
        slug = request.query_params.get("exam") or None
        if slug and slug not in exams:
            raise ValidationError({"exam": "No such exam."})
        limit = clamped_size(request, "limit", 50, MAX_LIMIT, "Use a whole number.")
        found = {key: people for key, people in collect(slug).items() if key[0] in exams}
        ranked = sorted(found, key=lambda key: (len(found[key]), max(when for _, when in found[key])), reverse=True)
        shown = ranked[:limit]
        stems = questions.fetch(shown)
        results = []
        for key in shown:
            exam, number = key
            question = stems.get(key)
            people = sorted(found[key], key=lambda item: item[1], reverse=True)
            results.append(
                {
                    "exam": exam,
                    "exam_code": exams[exam].code,
                    "provider": exams[exam].provider,
                    "number": number,
                    "id": f"{exam}.{number}",
                    "text": plain_text(question.stem)[0][:200] if question else "",
                    "count": len(people),
                    "last_at": people[0][1],
                    "users": [{"name": name, "at": when} for name, when in people],
                }
            )
        return Response({"results": results, "count": len(found)})
