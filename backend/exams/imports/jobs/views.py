from uuid import uuid4

from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from config.system_config import setting
from exams.core.inputs import body
from exams.imports.jobs import bulk, state
from exams.imports.jobs.access import check_capacity, is_stalled, job_data, load_job, start_deleting, visible_jobs
from exams.imports.jobs.new_exam import create_exam, exam_details, require_areas
from exams.imports.jobs.processing import WAITING, source_name
from exams.imports.jobs.upload_views import create_upload_job, detect_kind
from exams.store import files, imports

MAX_UPLOAD_BYTES = setting("imports", "multipart_max_mb") * 1024 * 1024


class ImportList(APIView):
    parser_classes = [MultiPartParser, JSONParser]

    def get(self, request):
        return Response(
            [
                job_data(job)
                for job in visible_jobs(
                    imports.list_jobs(None if request.user.is_admin else request.user.username), request.user.username
                )
            ]
        )

    def post(self, request):
        check_capacity(request.user)
        if request.content_type == "application/json":
            return create_upload_job(request)
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "Attach the file to import."})
        if upload.size > MAX_UPLOAD_BYTES:
            raise ValidationError({"file": f"The file can be at most {MAX_UPLOAD_BYTES // 2**20} MB."})
        data = upload.read()
        job = imports.create_job(
            imports.ImportJob(
                id=uuid4().hex[:16],
                user=request.user.username,
                kind=detect_kind(data[:16], allow_pdf=False),
                filename=upload.name[:200],
                status="uploaded",
            )
        )
        files.put("imports", f"{job.id}/source", data, "application/octet-stream")
        return Response(job_data(job), status=201)


def begin(job_id, expected, change):
    """Move a job out of `expected` status; the check and the write are one ETag-protected update, so a
    double click cannot run it twice.
    """

    def guarded(stored):
        if stored.status != expected:
            raise ValidationError({"status": f"This import is not {expected} any more."})
        if stored.stage == bulk.STAGE:
            raise ValidationError({"status": "The decisions are still being updated; try again in a moment."})
        change(stored)

    imports.update_job(job_id, guarded)


def queue_job(job_id):
    """Queues the job for a worker; when that fails the job is marked failed, not left waiting for a
    worker that was never told.
    """
    try:
        imports.enqueue(job_id)
    except Exception:
        state.set_fields(job_id, status="failed", error="The import could not be queued; try again.")
        raise


class ImportStart(APIView):
    def post(self, request, job_id):
        job = load_job(request, job_id)
        data = body(request)
        exam, new_exam = exam_details(data)
        require_areas(job, new_exam)
        mode, auto = data.get("mode", "add"), data.get("auto_approve") is True
        reject = data.get("auto_reject") is True
        only_new = data.get("only_new") is True
        if only_new and mode != "add":
            raise ValidationError(
                {"only_new": "Only new questions can be added to an exam, not combined with replace."}
            )
        if mode not in imports.MODES:
            raise ValidationError({"mode": "Choose add or replace."})
        if (auto or reject or mode != "add") and not request.user.is_admin:
            raise PermissionDenied("Only admins can replace questions or approve or reject them automatically.")
        if reject and not auto:
            raise ValidationError({"auto_reject": "Automatic rejection needs automatic approval."})
        begin(
            job.id,
            "uploaded",
            lambda stored: state.assign(
                stored,
                exam=exam,
                new_exam=new_exam,
                mode=mode,
                auto_approve=auto,
                auto_reject=reject,
                only_new=only_new,
                committer=request.user.username if auto else "",
                status="processing",
                stage=WAITING,
            ),
        )
        queue_job(job.id)
        return Response(job_data(imports.get_job(job.id)), status=202)


def restart_commit(job):
    """A commit whose worker is gone is queued again; the commit skips what it already added."""

    def guarded(stored):
        if stored.status != "committing" or not is_stalled(stored):
            raise ValidationError({"status": "This import is not stalled."})
        stored.stage, stored.error = WAITING, ""

    imports.update_job(job.id, guarded)
    imports.enqueue(job.id, "commit")
    return Response(job_data(imports.get_job(job.id)), status=202)


def restart_processing(job):
    """Queue a failed job's processing again; the results already saved for it are reused."""
    if files.size_of("imports", source_name(job.id)) is None or not (job.exam or job.new_exam):
        raise ValidationError({"status": "The file or the exam is missing; delete this import and upload it again."})
    state.set_fields(job.id, status="processing", stage=WAITING, error="", reason="")
    queue_job(job.id)


class ImportRetry(APIView):
    def post(self, request, job_id):
        job = load_job(request, job_id)
        if job.status != "failed" and not (job.status in ("processing", "committing") and is_stalled(job)):
            raise ValidationError({"status": "Only a failed import can be tried again."})
        if job.status == "committing":
            return restart_commit(job)
        restart_processing(job)
        return Response(job_data(imports.get_job(job.id)), status=202)


class ImportExam(APIView):
    """An admin changes which exam (or new exam, provider and code) a reviewed import is for."""

    def patch(self, request, job_id):
        if not request.user.is_admin:
            raise PermissionDenied("Only admins can change the exam of an import.")
        job = load_job(request, job_id)
        if job.status not in ("review", "failed"):
            raise ValidationError({"status": "The exam can be changed while an import is in review."})
        exam, new_exam = exam_details(body(request))
        require_areas(job, new_exam)
        if new_exam and job.new_exam.get("areas"):
            new_exam["areas"] = job.new_exam["areas"]
        # the closest questions and the areas depend on these, so a change means checking again
        recheck = (
            exam != job.exam or new_exam.get("areas_given") != job.new_exam.get("areas_given")
        ) and job.status == "review"

        def apply(stored):
            if stored.status != job.status:
                raise ValidationError({"status": "This import changed in the meantime; open it again."})
            stored.exam, stored.new_exam = exam, new_exam
            if recheck:
                stored.status, stored.stage = "processing", WAITING

        imports.update_job(job.id, apply)
        if recheck:
            queue_job(job.id)
        return Response(job_data(imports.get_job(job.id)))


class ImportDetail(APIView):
    def get(self, request, job_id):
        job = load_job(request, job_id)
        return Response(
            {
                **job_data(job),
                "counts": imports.summary(job.id) if job.status in ("review", "done", "committing") else job.counts,
            }
        )

    def delete(self, request, job_id):
        start_deleting(load_job(request, job_id))
        return Response(status=204)


class ImportCommit(APIView):
    def post(self, request, job_id):
        job = load_job(request, job_id)
        if not job.exam and not request.user.is_admin:
            raise PermissionDenied("An admin has to approve a new exam; ask one to open this import.")
        begin(
            job.id,
            "review",
            lambda stored: state.assign(
                stored,
                status="committing",
                stage=WAITING,
                committer=request.user.username,
                error="",
                done=0,
                total=0,
            ),
        )
        try:
            if not job.exam:
                exam = create_exam(job)
                state.set_fields(job.id, exam=exam.slug)
            imports.enqueue(job.id, "commit")
        except Exception:
            state.set_fields(job.id, status="review", stage="")
            raise
        return Response(job_data(imports.get_job(job.id)), status=202)
