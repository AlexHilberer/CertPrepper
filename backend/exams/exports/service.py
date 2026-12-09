"""The exporter's storage, as an API: it takes the next request, updates the export record, stores the PDF and
acknowledges the request. Only the service token may call it.
"""

from django.http import HttpResponse
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.core.inputs import body
from exams.store import exports as export_store
from exams.store import files
from exams.store.backend import RowNotFound
from exams.store.clients import queue, table
from exams.store.concurrency import modify_record
from exams.store.queues import Message
from exams.store.records import ExportRecord

# Longer than the worst build (pandoc 300 s + two 900 s LaTeX runs + downloads), so a running build is never handed out again.
LEASE_SECONDS = 70 * 60
CHANGEABLE = {"status", "source_version", "generated_at", "size", "error"}


def service_only(request):
    if request.user.id != "service":
        raise PermissionDenied("Only the export service may do this.")


class NextRequest(APIView):
    def post(self, request):
        service_only(request)
        messages = queue(export_store.QUEUE).receive(visibility_timeout=LEASE_SECONDS)
        if not messages:
            return Response(status=204)
        message = messages[0]
        return Response({"handle": message.handle, "content": message.content, "dequeue_count": message.dequeue_count})


class Done(APIView):
    def post(self, request):
        service_only(request)
        handle = body(request).get("handle")
        if not isinstance(handle, str) or not handle:
            raise ValidationError("handle is required.")
        queue(export_store.QUEUE).delete(Message(id="", content="", dequeue_count=0, handle=handle))
        return Response(status=204)


class RecordChanges(APIView):
    def patch(self, request, slug, key):
        service_only(request)
        changes = body(request)
        if not changes or set(changes) - CHANGEABLE:
            raise ValidationError(f"Only {sorted(CHANGEABLE)} can be changed.")

        def apply(record):
            for name, value in changes.items():
                setattr(record, name, value)

        try:
            modify_record(table(export_store.EXPORTS), slug, key, ExportRecord, apply)
        except RowNotFound as error:
            raise NotFound("The export record does not exist.") from error
        return Response(status=204)


class Pdf(APIView):
    def put(self, request, provider, slug, key):
        service_only(request)
        files.put("exports", export_store.pdf_name(provider, slug, key), request.stream.read(), "application/pdf")
        return HttpResponse(status=204)
