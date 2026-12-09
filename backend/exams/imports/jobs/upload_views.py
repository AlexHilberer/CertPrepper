"""Uploads (PDF dumps, ZIP) arrive in small pieces through the API, because a request through the
front proxy may last 45 s at most.
"""

from uuid import uuid4

from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from config.system_config import setting
from exams.core.inputs import body, is_whole, parse_int
from exams.imports.jobs import state
from exams.imports.jobs.access import job_data, load_job
from exams.imports.jobs.processing import source_name
from exams.store import files, imports

MAX_UPLOAD_BYTES = setting("imports", "max_upload_mb") * 1024 * 1024
MAX_PIECE_BYTES = setting("imports", "piece_mb") * 1024 * 1024
MAX_PIECES = MAX_UPLOAD_BYTES // (1024 * 1024) + 1


def whole(value, field, minimum):
    number = value if is_whole(value) else parse_int(value)
    if number is None or number < minimum:
        raise ValidationError({field: f"Send a whole number of at least {minimum}."})
    return number


def detect_kind(head, allow_pdf=True):
    head = head.lstrip(b"\xef\xbb\xbf \t\r\n")
    if head[:2] == b"PK":
        return "zip"
    if head[:5] == b"%PDF-" and allow_pdf:
        return "pdf"
    raise ValidationError({"file": "Upload a PDF or a ZIP with the questions as JSON."})


def create_upload_job(request):
    data = body(request)
    name = data.get("filename")
    if not isinstance(name, str) or not name.strip():
        raise ValidationError({"filename": "Give the name of the file."})
    size = whole(data.get("size"), "size", 1)
    if size > MAX_UPLOAD_BYTES:
        raise ValidationError({"size": f"A file can be at most {MAX_UPLOAD_BYTES // 2**20} MB."})
    job = imports.create_job(
        imports.ImportJob(
            id=uuid4().hex[:16], user=request.user.username, kind="", filename=name.strip()[:200], status="uploading"
        )
    )
    return Response({**job_data(job), "piece_size": MAX_PIECE_BYTES // 2}, status=201)


class ImportPiece(APIView):
    def put(self, request, job_id, index):
        job = load_job(request, job_id)
        position = whole(index, "piece", 0)
        if job.status != "uploading" or position >= MAX_PIECES:
            raise ValidationError({"piece": "This import is not receiving a file."})
        data = request.body
        if not data or len(data) > MAX_PIECE_BYTES:
            raise ValidationError({"piece": f"A piece holds 1 byte to {MAX_PIECE_BYTES // 2**20} MB."})
        files.stage_block("imports", source_name(job.id), position, data)
        imports.update_job(job.id, lambda stored: None)  # a received piece shows the upload is alive
        return Response(status=204)


class ImportComplete(APIView):
    def post(self, request, job_id):
        job = load_job(request, job_id)
        pieces = whole(body(request).get("pieces"), "pieces", 1)
        if job.status != "uploading" or pieces > MAX_PIECES:
            raise ValidationError({"pieces": "This import is not receiving a file."})
        name = source_name(job.id)
        try:
            files.commit_blocks("imports", name, pieces, "application/pdf")
        except ValueError as error:
            raise ValidationError({"pieces": str(error)}) from error
        try:
            kind = detect_kind(files.read_range("imports", name, 0, 16))
            if files.size_of("imports", name) > MAX_UPLOAD_BYTES:
                raise ValidationError({"file": f"A {kind.upper()} file can be at most {MAX_UPLOAD_BYTES // 2**20} MB."})
        except ValidationError:
            files.delete("imports", name)
            raise
        state.set_fields(job.id, kind=kind, status="uploaded")
        return Response(job_data(imports.get_job(job.id)))
