from datetime import datetime, timezone
from math import isfinite

from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from config.system_config import setting
from exams.accounts.permissions import Permissions
from exams.catalog.lookups import load_exam
from exams.catalog.serializers import NO_AREA
from exams.core.inputs import body, is_whole, whole_number
from exams.questions import scope
from exams.questions.lookups import exam_questions, verified_rows
from exams.store import attempts as attempt_store
from exams.store import questions
from exams.store import study as study_store
from exams.store.records import Attempt
from exams.study.exam import exam_mode
from exams.study.record.recording import checked_results, record_results
from exams.study.service import is_tracking

FINISHED_BY = ["submitted", "time_up"]
MAX_WEIGHT = setting("exam_mode", "max_weight")
MAX_BOOST = setting("exam_mode", "max_boost")
WEAK_BOXES = scope.MEMORY["poor"]


def parse_boost(raw):
    """`{weak, marked}` multipliers (whole numbers from 1 to MAX_BOOST, 1 when left out)."""
    if raw is None:
        return {"weak": 1, "marked": 1}
    if not isinstance(raw, dict) or any(key not in ("weak", "marked") for key in raw):
        raise ValidationError({"boost": "Use an object with weak and marked."})
    if any(not is_whole(value) or not 1 <= value <= MAX_BOOST for value in raw.values()):
        raise ValidationError({"boost": f"Use whole numbers from 1 to {MAX_BOOST}."})
    return {"weak": raw.get("weak", 1), "marked": raw.get("marked", 1)}


def favoured(rows, saved, boost):
    """{number: multiplier} of the questions the person struggles with or marked as difficult."""
    favour = {}
    for row in rows:
        number = row["number"]
        multiplier = (boost["weak"] if scope.memory_of(saved, number) in WEAK_BOXES else 1) * (
            boost["marked"] if number in saved.marked else 1
        )
        if multiplier > 1:
            favour[number] = multiplier
    return favour


def parse_weights(raw, exam):
    """`{area id or "none": weight}` as `{area id: weight}`, or None when no wish was given."""
    if raw is None:
        return None
    allowed = {str(area["id"]): area["id"] for area in exam.areas} | {NO_AREA: 0}
    if not isinstance(raw, dict) or any(key not in allowed for key in raw):
        raise ValidationError({"weights": f"Use an object keyed by area ids {sorted(allowed)}."})
    if any(
        type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= MAX_WEIGHT for value in raw.values()
    ) or not any(raw.values()):
        raise ValidationError({"weights": f"Weights must be numbers from 0 to {MAX_WEIGHT}, and at least one above 0."})
    return {allowed[key]: value for key, value in raw.items()}


class ExamStartView(APIView):
    def post(self, request, slug):
        exam = load_exam(slug)
        data = body(request)
        saved = study_store.get_study(request.user.id, slug)
        rows = scope.without_hidden(questions.scan(slug, cached=True), saved)
        boost = parse_boost(data.get("boost"))
        include_unverified = data.get("include_unverified") is True
        available = len(rows if include_unverified else verified_rows(rows))
        count = data.get("count", min(exam_mode.DEFAULT_COUNT, available))
        if not is_whole(count) or not 1 <= count <= available:
            raise ValidationError({"count": f"Choose a whole number from 1 to {available}."})
        numbers, groups = exam_mode.build_exam(
            rows,
            count,
            parse_weights(data.get("weights"), exam),
            include_unverified=include_unverified,
            favour=favoured(rows, saved, boost),
        )
        found = exam_questions(exam, numbers, Permissions(request.user))
        return Response(
            {
                "questions": [found[number] for number in numbers],
                "groups": groups,
                "pass_percent": exam_mode.PASS_PERCENT,
            }
        )


def attempt_data(attempt):
    return {
        "id": attempt.id,
        "taken_at": attempt.taken_at,
        "points": attempt.points,
        "max_points": attempt.max_points,
        "percent": attempt.points * 100 // attempt.max_points,
        "passed": exam_mode.is_passed(attempt.points, attempt.max_points),
        "questions": attempt.questions,
        "time_limit": attempt.time_limit,
        "time_used": attempt.time_used,
        "finished_by": attempt.finished_by,
    }


def attempts_payload(user, slug):
    return [attempt_data(attempt) for attempt in attempt_store.list_attempts(user.id, slug)]


class AttemptListView(APIView):
    def get(self, request, slug):
        load_exam(slug)
        return Response(attempts_payload(request.user, slug))

    def post(self, request, slug):
        load_exam(slug)
        data = body(request)
        max_points, questions_count = whole_number(data, "max_points", 1), whole_number(data, "questions", 1)
        points, time_limit, time_used = (
            whole_number(data, "points"),
            whole_number(data, "time_limit"),
            whole_number(data, "time_used"),
        )
        if points > max_points:
            raise ValidationError({"points": "Cannot be more than max_points."})
        if data.get("finished_by") not in FINISHED_BY:
            raise ValidationError({"finished_by": f"Choose one of {FINISHED_BY}."})
        results = checked_results(slug, data) if data.get("results") is not None else []
        if not is_tracking(request.user, "exam"):
            return Response(status=204)
        moment = datetime.now(timezone.utc)
        attempt = Attempt(
            user=request.user.id,
            exam=slug,
            id=moment.strftime("%Y%m%d%H%M%S%f"),
            taken_at=moment.isoformat(),
            points=points,
            max_points=max_points,
            questions=questions_count,
            time_limit=time_limit,
            time_used=time_used,
            finished_by=data["finished_by"],
        )
        attempt_store.save_attempt(attempt)
        record_results(request.user, slug, "exam", results)
        return Response(attempt_data(attempt), status=201)

    def delete(self, request, slug):
        load_exam(slug)
        attempt_store.delete_attempts(request.user.id, slug)
        return Response(status=204)


class AttemptDetailView(APIView):
    def delete(self, request, slug, attempt_id):
        load_exam(slug)
        attempt_store.delete_attempt(request.user.id, slug, attempt_id)
        return Response(status=204)
