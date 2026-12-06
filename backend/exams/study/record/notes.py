from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from config.system_config import setting
from exams.catalog.lookups import load_exam
from exams.core.inputs import body
from exams.store import notes as notes_store
from exams.study.record.recording import known_numbers

MAX_NOTE_CHARS = setting("study", "max_note_chars")


class NotesView(APIView):
    def get(self, request, slug):
        load_exam(slug)
        return Response({"numbers": notes_store.numbers_of_exam(request.user.id, slug)})


class NoteView(APIView):
    def get(self, request, slug, number):
        load_exam(slug)
        return Response({"text": notes_store.get_note(request.user.id, slug, number)})

    def put(self, request, slug, number):
        load_exam(slug)
        text = body(request).get("text")
        if not isinstance(text, str) or len(text) > MAX_NOTE_CHARS:
            raise ValidationError({"text": f"Send a text of at most {MAX_NOTE_CHARS} characters."})
        if not known_numbers(slug, [number]):
            raise NotFound("No such question.")
        return Response({"text": notes_store.put_note(request.user.id, slug, number, text)})
