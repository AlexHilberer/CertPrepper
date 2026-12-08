from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.catalog.lookups import load_exam
from exams.core.inputs import body, whole_number
from exams.store import questions
from exams.store import study as study_store
from exams.study.record import memory
from exams.study.record.recording import checked_results, known_numbers, mode_of, record_results
from exams.study.service import is_tracking


def memory_payload(user, slug):
    """The person's record; a hidden question that was deleted stays stored (a restore brings it back) but is not listed."""
    payload = memory.payload(study_store.get_study(user.id, slug))
    if payload["hidden"]:
        payload["hidden"] = sorted(set(payload["hidden"]) & {row["number"] for row in questions.scan(slug)})
    return payload


def study_payload(user, slug):
    tracking = {mode: is_tracking(user, mode) for mode in memory.MODES}
    return {"tracking": tracking, **memory_payload(user, slug)}


class StudyView(APIView):
    def get(self, request, slug):
        load_exam(slug)
        return Response(study_payload(request.user, slug))

    def delete(self, request, slug):
        load_exam(slug)
        mode = mode_of(request.query_params.get("mode"), required=False)
        study_store.modify_study(request.user.id, slug, lambda saved: memory.delete_results(saved, mode=mode))
        return Response(status=204)


class StudyMarksView(APIView):
    def delete(self, request, slug):
        load_exam(slug)
        mode = mode_of(request.query_params.get("mode"), required=False)
        study_store.modify_study(request.user.id, slug, lambda saved: memory.delete_marks(saved, mode))
        return Response(status=204)


class StudyQuestionView(APIView):
    def delete(self, request, slug, number):
        load_exam(slug)
        mode = mode_of(request.query_params.get("mode"), required=False)
        study_store.modify_study(request.user.id, slug, lambda saved: memory.delete_results(saved, number, mode))
        return Response(status=204)


class StudyResultsView(APIView):
    def post(self, request, slug):
        load_exam(slug)
        data = body(request)
        record_results(request.user, slug, mode_of(data.get("mode")), checked_results(slug, data))
        return Response(status=204)


class StudyTagsView(APIView):
    def put(self, request, slug):
        load_exam(slug)
        data = body(request)
        number = whole_number(data, "number", 1)
        tags = data.get("tags", [])
        marked = data.get("marked")
        if not isinstance(tags, list) or (marked is not None and not isinstance(marked, bool)):
            raise ValidationError({"tags": "Send a list of tag names and true or false for marked."})
        if not known_numbers(slug, [number]):
            raise NotFound("No such question.")
        study_store.modify_study(request.user.id, slug, lambda saved: memory.set_tags(saved, number, tags, marked))
        return Response(memory_payload(request.user, slug))

    def delete(self, request, slug):
        load_exam(slug)
        name = request.query_params.get("name", "")
        study_store.modify_study(request.user.id, slug, lambda saved: memory.delete_tag(saved, name))
        return Response(status=204)


class StudyHiddenView(APIView):
    def put(self, request, slug):
        load_exam(slug)
        data = body(request)
        number = whole_number(data, "number", 1)
        hidden = data.get("hidden")
        if not isinstance(hidden, bool):
            raise ValidationError({"hidden": "Send true or false."})
        if hidden and not known_numbers(slug, [number]):
            raise NotFound("No such question.")
        study_store.modify_study(request.user.id, slug, lambda saved: memory.set_hidden(saved, number, hidden))
        return Response(memory_payload(request.user, slug))


class TagRenameView(APIView):
    def post(self, request, slug):
        load_exam(slug)
        data = body(request)
        study_store.modify_study(
            request.user.id, slug, lambda saved: memory.rename_tag(saved, data.get("from", ""), data.get("to", ""))
        )
        return Response(memory_payload(request.user, slug))
