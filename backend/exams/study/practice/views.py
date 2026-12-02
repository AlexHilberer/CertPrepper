import json
from math import ceil

from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from config.system_config import setting
from exams.catalog.lookups import load_exam
from exams.core.inputs import body, whole_number
from exams.core.pagination import DEFAULT_SIZE, MAX_SIZE, clamped_size
from exams.questions import scope
from exams.questions.lookups import verified_rows
from exams.questions.params import seeded
from exams.store import progress as progress_store
from exams.store import questions
from exams.store import study as study_store
from exams.study.record import memory
from exams.study.record.recording import record_results
from exams.study.service import is_tracking

MAX_RESPONSE_CHARS = setting("progress", "max_response_chars")


def clean_response(response):
    """The answer the person gave, kept so a later visit shows it again; anything oversized is a 400."""
    if response is not None and (
        not isinstance(response, (dict, list)) or len(json.dumps(response)) > MAX_RESPONSE_CHARS
    ):
        raise ValidationError({"response": "Send the selected answer as a small JSON object or list."})
    return response


def first_unanswered(numbers, answered):
    """The first question, in exam order, that has no stored result; None when every one is answered."""
    return next((number for number in numbers if str(number) not in answered), None)


def resume_page(numbers, unanswered, size):
    """The page holding the first unanswered question (the last page when none is left)."""
    pages = max(1, ceil(len(numbers) / size))
    return pages if unanswered is None else numbers.index(unanswered) // size + 1


class ProgressAnswersView(APIView):
    def get(self, request, slug):
        load_exam(slug)
        return Response(
            progress_store.get_progress(request.user.id, slug).responses
            if is_tracking(request.user, "practice")
            else {}
        )


def page_size(request, name="size"):
    return clamped_size(request, name, DEFAULT_SIZE, MAX_SIZE)


def progress_payload(user, slug, size, verified_only, rows=None, seed_request=None, own_unverified=False):
    """How far the person is through the practice list, in the order of `?seed=` on `seed_request` (the random order the runner shows); `rows` are the exam's scanned questions when known."""
    saved = progress_store.get_progress(user.id, slug)
    rows = scope.without_hidden(
        questions.scan(slug, cached=True) if rows is None else rows, study_store.get_study(user.id, slug)
    )
    if verified_only:
        rows = verified_rows(rows, user.username if own_unverified else "")
    rows = rows if seed_request is None else seeded(seed_request, rows)
    numbers = [row["number"] for row in rows]
    results = [saved.results[str(number)] for number in numbers if str(number) in saved.results]
    unanswered = first_unanswered(numbers, saved.results)
    return {
        "enabled": is_tracking(user, "practice"),
        "total": len(numbers),
        "answered": len(results),
        "correct": sum(correct == possible for correct, possible in results),
        "last_number": saved.last_number,
        "resume_number": unanswered,
        "resume_page": resume_page(numbers, unanswered, size),
    }


class ProgressView(APIView):
    def get(self, request, slug):
        load_exam(slug)
        size = page_size(request)
        return Response(
            progress_payload(
                request.user,
                slug,
                size,
                request.query_params.get("verified_only") == "1",
                seed_request=request,
                own_unverified=request.query_params.get("own_unverified") == "1",
            )
        )

    def put(self, request, slug):
        load_exam(slug)
        data = body(request)
        number, total = whole_number(data, "number", 1), whole_number(data, "total", 1)
        correct = whole_number(data, "correct")
        if correct > total:
            raise ValidationError({"correct": "Cannot be more than total."})
        if questions.get_question(slug, number) is None:
            raise ValidationError({"number": "No such question."})
        if is_tracking(request.user, "practice"):
            progress_store.record_result(
                request.user.id,
                slug,
                number,
                correct,
                total,
                clean_response(data.get("response")),
                forget_response="response" in data and data["response"] is None,
            )
            record_results(request.user, slug, "practice", [(number, memory.outcome_of(correct, total), False)])
        return Response(status=204)

    def delete(self, request, slug):
        load_exam(slug)
        progress_store.delete_progress(request.user.id, slug)
        return Response(status=204)
