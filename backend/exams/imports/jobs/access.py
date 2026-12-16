from datetime import datetime, timedelta, timezone

from rest_framework.exceptions import NotFound, ValidationError

from config.system_config import setting
from exams.imports.jobs import state
from exams.store import imports


def load_job(request, job_id):
    """The job when it is the user's own or the user is an admin; anything else looks like it does not exist."""
    job = imports.get_job(job_id)
    if job is None or job.status == "deleting" or not (request.user.is_admin or job.user == request.user.username):
        raise NotFound("Import not found.")
    return job


STALE_HOURS = setting("imports", "stale_hours")


def is_stalled(job):
    """A running job nobody has touched for hours: its worker is gone."""
    if job.status not in ("processing", "committing"):
        return False
    return datetime.now(timezone.utc) - datetime.fromisoformat(job.updated_at) > timedelta(hours=STALE_HOURS)


ABANDONED_AFTER = timedelta(minutes=setting("imports", "abandoned_after_minutes"))
FOREIGN_ABANDONED_AFTER = timedelta(hours=setting("imports", "foreign_abandoned_after_hours"))


def is_abandoned(job, username=None):
    limit = ABANDONED_AFTER if job.user == username else FOREIGN_ABANDONED_AFTER
    return job.status == "uploading" and datetime.now(timezone.utc) - datetime.fromisoformat(job.updated_at) > limit


def start_deleting(job):
    """Hides the job at once and has a worker remove its rows and files; the person does not wait for that."""
    previous = []

    def mark(stored):
        if stored.status in ("processing", "committing") and not is_stalled(stored):
            raise ValidationError({"status": "This import is busy; delete it when it has finished."})
        previous.append(stored.status)
        stored.status = "deleting"

    imports.update_job(job.id, mark)
    try:
        imports.enqueue(job.id, "delete")
    except Exception:
        state.set_fields(job.id, status=previous[-1])
        raise


def visible_jobs(jobs, username=None):
    """The jobs to show: the person's interrupted uploads are sent for deletion (nobody has to remove
    them by hand) and deleted ones are gone.
    """
    shown = []
    for job in jobs:
        if job.status == "deleting":
            continue
        if is_abandoned(job, username):
            try:
                start_deleting(job)
                continue
            except Exception:  # a listing never fails because of the clean-up; the job just stays for now
                pass
        shown.append(job)
    return shown


MAX_ACTIVE_JOBS = setting("imports", "max_active_jobs")
ACTIVE = ("uploading", "uploaded", "processing", "committing")


def check_capacity(user):
    """A person can have a few imports in flight at once (admins are not limited); each one can cost model tokens."""
    if user.is_admin:
        return
    active = [
        job
        for job in visible_jobs(imports.list_jobs(user.username), user.username)
        if job.status in ACTIVE and not is_stalled(job)
    ]
    if len(active) >= MAX_ACTIVE_JOBS:
        raise ValidationError(
            {"status": f"You have {MAX_ACTIVE_JOBS} imports in progress; finish or delete one first."}
        )


def job_data(job):
    stalled = is_stalled(job)
    return {
        "id": job.id,
        "user": job.user,
        "kind": job.kind,
        "filename": job.filename,
        "status": "failed" if stalled else job.status,
        "exam": job.exam or None,
        "new_exam": job.new_exam or None,
        "stage": job.stage,
        "error": "This import stopped unexpectedly; delete it and upload the file again." if stalled else job.error,
        "reason": "" if stalled else job.reason,
        "counts": job.counts,
        "mode": job.mode,
        "auto_approve": job.auto_approve,
        "auto_reject": job.auto_reject,
        "only_new": job.only_new,
        "warnings": job.warnings,
        "progress": {"done": job.done, "total": job.total},
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }
