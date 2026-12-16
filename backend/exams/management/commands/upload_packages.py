import io
import json
import tempfile
import time
import zipfile
from pathlib import Path
from uuid import uuid4

from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from exams.imports import known
from exams.imports.jobs import auto_approve, commit, processing
from exams.store import catalog, files, imports, users
from exams.store.records import Provider

POLL_SECONDS = 15
ACTIVE = ("uploading", "uploaded", "processing", "committing")
BLOCKING = (*ACTIVE, "review")


def packages_of(folder):
    """[(provider slug, exam slug, folder)] of every upload package below `folder`."""
    return sorted(
        (path.parent.parent.name, path.parent.name, path.parent) for path in Path(folder).glob("*/*/exam.json")
    )


def unrecognised(folder):
    """Top-level entries of `folder` that are no package."""
    packages = {path.parent.parent.name for path in Path(folder).glob("*/*/exam.json")}
    return sorted(
        path.name
        for path in Path(folder).iterdir()
        if not path.name.startswith(".") and path.name != "providers.json" and path.name not in packages
    )


def zip_of(package):
    handle = io.BytesIO()
    with zipfile.ZipFile(handle, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(package.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(package).as_posix())
    return handle.getvalue()


def ensure_providers(folder):
    """Create the providers named in providers.json with their levels."""
    path = Path(folder) / "providers.json"
    for slug, entry in (json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}).items():
        provider = catalog.get_provider(slug, include_deleted=True)
        if provider is None:
            catalog.save_provider(Provider(slug=slug, name=entry.get("name") or slug, levels=entry.get("levels", [])))
        elif any(level not in provider.levels for level in entry.get("levels", [])):
            provider.levels = provider.levels + [level for level in entry["levels"] if level not in provider.levels]
            catalog.save_provider(provider)


class Command(BaseCommand):
    help = "Load upload packages (<provider>/<exam>/exam.json plus images/) through the import pipeline as an admin"

    def add_arguments(self, parser):
        parser.add_argument("folder")
        parser.add_argument("--provider")
        parser.add_argument("--exam")
        parser.add_argument("--admin", help="Username of the admin the jobs belong to (default: the first admin)")
        parser.add_argument("--auto-approve", action="store_true")
        parser.add_argument(
            "--auto-reject", action="store_true", help="With --auto-approve: discard what it leaves for a review"
        )
        parser.add_argument("--replace", action="store_true", help="Reload exams that already exist")
        parser.add_argument(
            "--only-new", action="store_true", help="Add only the questions an existing exam does not have"
        )
        parser.add_argument(
            "--skip-known",
            action="store_true",
            help="Load only the questions an exam does not hold yet (decided without a model), wait for the jobs "
            "and fail on anything that could not be started or failed",
        )
        parser.add_argument("--timeout-minutes", type=int, default=240, help="With --skip-known: how long to wait")
        parser.add_argument(
            "--no-match",
            action="store_true",
            help="Skip the duplicate check (with --skip-known only for exams that are created)",
        )
        parser.add_argument(
            "--max-parallel", type=int, default=0, help="Keep at most this many exams unfinished (0: no limit)"
        )
        parser.add_argument("--inline", action="store_true", help="Process here instead of through the queue")

    def handle(
        self,
        folder,
        provider=None,
        exam=None,
        admin=None,
        auto_approve=False,
        auto_reject=False,
        replace=False,
        no_match=False,
        only_new=False,
        inline=False,
        max_parallel=0,
        skip_known=False,
        timeout_minutes=240,
        **options,
    ):
        if not Path(folder).is_dir():
            raise CommandError(f"Folder not found: {folder}")
        only_new = only_new or skip_known
        if auto_reject and not auto_approve:
            raise CommandError("--auto-reject needs --auto-approve.")
        if only_new and no_match and not skip_known:
            raise CommandError("--only-new needs the duplicate check; leave out --no-match.")
        admin_user = (
            users.find_user(admin)
            if admin
            else next((user for user in users.list_users() if user.role == "admin"), None)
        )
        if admin_user is None or admin_user.role != "admin":
            raise CommandError("No admin user found; pass --admin or create one.")
        ensure_providers(folder)
        started, problems, self.reported, self.purge_done = [], [], set(), skip_known
        deadline = time.monotonic() + timeout_minutes * 60 if skip_known else None
        if skip_known and not (provider or exam):
            problems.extend(
                f"{name}: not a package (<provider>/<exam>/exam.json), ignored" for name in unrecognised(folder)
            )
        with tempfile.TemporaryDirectory() as scratch:
            for provider_slug, exam_slug, package in packages_of(folder):
                if (provider and provider != provider_slug) or (exam and exam != exam_slug):
                    continue
                document = json.loads((package / "exam.json").read_text(encoding="utf-8"))
                code = (document.get("exam") or {}).get("code") or ""
                existing, slug = self.find_exam(provider_slug, exam_slug, code, skip_known, problems)
                if slug is None:
                    continue
                if existing and existing.deleted_at:
                    self.skipped(f"{slug}: deleted, skipped (an admin can restore it)", skip_known, problems)
                    continue
                if existing and not (replace or only_new):
                    self.stdout.write(f"{slug}: exists, skipped (use --replace, or --only-new to add what is missing)")
                    continue
                if any(
                    job.filename == f"{slug}.zip" and self.is_active(job, skip_known) for job in imports.list_jobs(None)
                ):
                    self.stdout.write(f"{slug}: already queued, skipped")
                    continue
                if existing and skip_known:
                    news = known.new_positions(document, package, slug)
                    self.stdout.write(f"{slug}: {len(news)} new of {len(document['questions'])} questions")
                    if not news:
                        continue
                    package = known.write_filtered(
                        package, document, news, Path(scratch) / f"{provider_slug}-{exam_slug}"
                    )
                if existing and not only_new:
                    self.stdout.write(f"{slug}: replacing {existing.counts.get('questions', 0)} questions")
                self.wait_for_slot(started, max_parallel, deadline)
                job = imports.create_job(
                    imports.ImportJob(
                        id=uuid4().hex[:16],
                        user=admin_user.username,
                        kind="zip",
                        filename=f"{slug}.zip",
                        status="processing",
                        stage=processing.WAITING,
                        exam=slug if existing else "",
                        new_exam={} if existing else {"provider": provider_slug},
                        mode="replace" if existing and not only_new else "add",
                        auto_approve=auto_approve,
                        auto_reject=auto_reject,
                        committer=admin_user.username if auto_approve else "",
                        no_match=no_match and not (existing and only_new),
                        only_new=only_new and bool(existing),
                    )
                )
                files.put("imports", processing.source_name(job.id), zip_of(package), "application/zip")
                started.append((slug, job.id))
                if inline:
                    self.run_inline(job.id, admin_user.username)
                else:
                    imports.enqueue(job.id)
                self.stdout.write(f"{slug}: job {job.id}")
        self.stdout.write(f"{len(started)} packages started")
        if skip_known:
            self.finish(started, problems, deadline)

    def find_exam(self, provider_slug, exam_slug, code, skip_known, problems):
        """(existing exam or None, slug or None when the package cannot be loaded)."""
        if skip_known:
            try:
                existing = known.resolve_exam(provider_slug, exam_slug, code)
            except known.AmbiguousExam as error:
                problems.append(str(error))
                self.stdout.write(f"{exam_slug}: {error}, skipped")
                return None, None
            if existing:
                return existing, existing.slug
        slug = slugify(code)
        if not slug:
            self.skipped(f"{exam_slug}: no exam code in exam.json, skipped", skip_known, problems)
            return None, None
        return catalog.get_exam(slug, include_deleted=True), slug

    def skipped(self, message, skip_known, problems):
        self.stdout.write(message)
        if skip_known:
            problems.append(message)

    @staticmethod
    def is_active(job, skip_known):
        """Whether the job still blocks its exam."""
        return job.status in BLOCKING if skip_known else job.status != "done"

    def finish(self, started, problems, deadline):
        """Waits for the jobs (deleting each finished one meanwhile), prints one line each and fails on any problem."""
        self.collect(started)
        while any(self.is_busy(job_id) for _, job_id in started):
            if time.monotonic() > deadline:
                problems.append("timed out while waiting for the jobs")
                break
            time.sleep(POLL_SECONDS)
            self.collect(started)
        self.collect(started)
        for slug, job_id in started:
            if job_id in self.reported:
                continue
            job = imports.get_job(job_id)
            self.stdout.write(f"{slug}: {job.status if job else 'missing'} {job.counts if job else {}}")
            if not job or job.status in ACTIVE or job.status == "failed":
                problems.append(f"{slug}: {job.error if job and job.error else job.status if job else 'missing'}")
        if problems:
            raise CommandError("; ".join(problems))

    def collect(self, started):
        """With --skip-known (the system import): report and delete the jobs that are done by now."""
        if not self.purge_done:
            return
        for slug, job_id in started:
            job = imports.get_job(job_id)
            if job_id not in self.reported and job and job.status == "done":
                self.stdout.write(f"{slug}: done {job.counts}")
                processing.purge(job_id)
                self.reported.add(job_id)

    def wait_for_slot(self, started, limit, deadline=None):
        self.collect(started)
        while limit and sum(self.is_busy(job_id) for _, job_id in started) >= limit:
            if deadline and time.monotonic() > deadline:
                raise CommandError("timed out while waiting for a free slot")
            time.sleep(POLL_SECONDS)
            self.collect(started)

    @staticmethod
    def is_busy(job_id):
        job = imports.get_job(job_id)
        return bool(job) and (
            job.status in ("processing", "committing") or (job.status == "review" and job.auto_approve)
        )

    def run_inline(self, job_id, username):
        processing.process_document(job_id)
        job = imports.get_job(job_id)
        if job.auto_approve and job.status == "review":
            auto_approve.run(job_id, username)
            commit.run_commit(job_id)
        elif job.status == "review":
            self.stdout.write(f"{job_id}: needs review in the app")
