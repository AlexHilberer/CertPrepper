from rest_framework.response import Response
from rest_framework.views import APIView

from exams.catalog.lookups import load_exam
from exams.catalog.views import exam_payload
from exams.store import questions
from exams.study.exam.views import attempts_payload
from exams.study.practice.views import page_size, progress_payload
from exams.study.record.views import study_payload

PARTS = ("exam", "progress", "study", "attempts")


class ExamOverviewView(APIView):
    """What a page about one exam needs in one round trip: the exam, the person's practice progress, study record and attempts.

    `parts` (comma separated, default all) limits the answer; `size`, `verified_only` and `seed` (the random order) narrow the practice
    progress, `exam_verified_only` the counts of the exam; `own_unverified` and `exam_own_unverified` add the unverified questions the person created to the verified ones.
    """

    def get(self, request, slug):
        load_exam(slug)
        flag = request.query_params.get
        wanted = [part for part in (flag("parts") or ",".join(PARTS)).split(",") if part in PARTS]
        size = page_size(request)
        rows = questions.scan(slug, cached=True) if {"exam", "progress"} <= set(wanted) else None
        makers = {
            "exam": lambda: exam_payload(
                request.user, slug, flag("exam_verified_only") == "1", rows, flag("exam_own_unverified") == "1"
            ),
            "progress": lambda: progress_payload(
                request.user, slug, size, flag("verified_only") == "1", rows, request, flag("own_unverified") == "1"
            ),
            "study": lambda: study_payload(request.user, slug),
            "attempts": lambda: attempts_payload(request.user, slug),
        }
        return Response({part: makers[part]() for part in wanted})
