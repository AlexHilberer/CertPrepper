from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.permissions import Permissions
from exams.core.pagination import paginate
from exams.questions import browse, verification
from exams.questions.lookups import exam_ref, maintained_by_slug, summaries_of
from exams.questions.params import choice
from exams.questions.problems import problem_filter, problems_of

MIN_SEARCH = 3


class BrowseQuestions(APIView):
    """One list of questions for maintainers and admins: a `preset` (unverified, problems, retired, unchecked,
    findings, all) in one exam (`exam`) or every exam the user maintains, narrowed by `q`, `area`, `type` and
    `verdict`, with the ids of all matches in `all_ids`.
    """

    def get(self, request):
        permissions = Permissions(request.user)
        exams = maintained_by_slug(permissions, "Only maintainers can browse questions.")
        exams = browse.scoped_exams(request, exams)
        slug = request.query_params.get("exam", "")
        preset = choice(request, "preset", browse.PRESETS, "unverified")
        problem, state = problem_filter(request)
        text = request.query_params.get("q", "").strip()
        if text and not slug and len(text) < MIN_SEARCH:
            raise ValidationError({"q": f"Type at least {MIN_SEARCH} characters to search all exams."})
        filters = browse.request_filters(request)
        stored = browse.stored_checks(exams)
        rows = browse.rows_for(preset, exams, stored, problem, state, loose=preset == "unchecked", **filters)
        if preset == "unchecked":
            rows = browse.with_stale(rows, stored)
        rows = browse.search(request, rows)
        rows = browse.sorted_rows(rows, preset, exams)
        envelope, page_rows = paginate(request, rows)
        return Response(
            {
                **envelope,
                "results": self.cards(page_rows, exams, stored, permissions),
                "all_ids": [f"{row['exam']}.{row['number']}" for row in rows][: browse.MAX_SELECTED],
            }
        )

    @staticmethod
    def cards(page_rows, exams, stored, permissions):
        def build(row, question, data):
            check = stored.get(row["exam"], {}).get(row["number"])
            return {
                "id": question.id,
                **exam_ref(exams[row["exam"]]),
                "question": data,
                "check": verification.check_data(check, question) if check else None,
                "problems": problems_of(row),
            }

        return summaries_of(page_rows, exams, permissions, build)
