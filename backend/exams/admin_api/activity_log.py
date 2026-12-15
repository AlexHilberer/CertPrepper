"""The admin's activity log: what people added, verified, imported, flagged and built, newest first,
each entry with the page where it can be looked at.
"""

from datetime import datetime, timedelta

from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from config.system_config import setting
from exams.accounts.permissions import IsAppAdmin
from exams.core.pagination import clamped_size
from exams.store import catalog, exports, flags, imports, questions
from exams.store import users as user_store

GROUP_GAP = timedelta(minutes=setting("activity", "group_gap_minutes"))
KINDS = ("added", "verified", "import", "flagged", "pdfs")
DEFAULT_KINDS = (
    "added",
    "verified",
    "import",
    "flagged",
)  # PDF builds are many (the weekly rebuild), so they are opt-in
MAX_LIMIT = setting("activity", "max_limit")
FLAG_LABELS = {"retired": "retired", "wrong_answer": "wrong answer", "other": "other", "sync_conflict": "sync conflict"}


def plural(count, noun):
    return f"{count} {noun}{'' if count == 1 else 's'}"


def grouped(rows, person, when):
    """[(person, exam, latest time, count)] of rows grouped by person and exam, a new group starting
    after a gap of GROUP_GAP.
    """
    groups = []
    for row in sorted(rows, key=lambda item: (person(item), item["exam"], when(item))):
        stamp = datetime.fromisoformat(when(row))
        last = groups[-1] if groups else None
        if (
            last
            and last["person"] == person(row)
            and last["exam"] == row["exam"]
            and stamp - last["stamp"] <= GROUP_GAP
        ):
            last["stamp"], last["count"] = stamp, last["count"] + 1
        else:
            groups.append({"person": person(row), "exam": row["exam"], "first": stamp, "stamp": stamp, "count": 1})
    return groups


class Feed:
    def __init__(self):
        self.exams = {exam.slug: exam for exam in catalog.list_exams()}
        self.names = user_store.shown_names(user_store.list_users())
        self.entries = []

    def name(self, username):
        return self.names.get(username, username)

    def add(self, kind, when, user, exam_slug, text, link, key):
        exam = self.exams.get(exam_slug)
        self.entries.append(
            {
                "id": f"{kind}:{key}",
                "kind": kind,
                "when": when,
                "user": user,
                "user_name": self.name(user) if user else "",
                "exam": exam_slug,
                "exam_code": exam.code if exam else "",
                "text": text,
                "link": link,
            }
        )

    def code(self, slug):
        return self.exams[slug].code if slug in self.exams else slug

    def questions_added(self):
        rows = [row for row in questions.scan(created_by_set=True) if row["exam"] in self.exams]
        for group in grouped(rows, lambda row: row["created_by"], lambda row: row["created_at"]):
            self.add(
                "added",
                group["stamp"].isoformat(),
                group["person"],
                group["exam"],
                f"{self.name(group['person'])} added {plural(group['count'], 'question')} to {self.code(group['exam'])}",
                f"/review?kind=unverified&exam={group['exam']}",
                f"{group['person']}:{group['exam']}:{group['first'].isoformat()}",
            )

    def questions_verified(self):
        for row in questions.scan(verified_at_set=True):
            if row["exam"] in self.exams and row["verified_by"]:
                exam = self.exams[row["exam"]]
                self.add(
                    "verified",
                    row["verified_at"],
                    row["verified_by"],
                    row["exam"],
                    f"{self.name(row['verified_by'])} verified question #{row['number']} of {exam.code}",
                    f"/{exam.provider}/{exam.slug}/questions/{exam.slug}.{row['number']}/edit",
                    f"{row['exam']}.{row['number']}:{row['verified_at']}",
                )

    def import_jobs(self):
        for job in imports.list_jobs():
            if job.status in ("deleting", "uploading"):
                continue
            target = self.code(job.exam) if job.exam else (job.new_exam.get("code") or "a new exam")
            self.add(
                "import",
                job.created_at,
                job.user,
                job.exam,
                f"{self.name(job.user)} uploaded {job.filename or 'a file'} for {target}",
                f"/import/{job.id}",
                f"{job.id}:uploaded",
            )

    def flagged(self):
        for flag in flags.all_rows():
            if flag.exam in self.exams:
                self.add(
                    "flagged",
                    flag.created_at,
                    flag.username,
                    flag.exam,
                    f"{self.name(flag.username)} flagged question #{flag.number} of {self.code(flag.exam)} ({FLAG_LABELS.get(flag.kind, flag.kind)})",
                    f"/review?kind=flags&exam={flag.exam}",
                    f"{flag.exam}:{flag.number}:{flag.id}",
                )

    def pdfs(self):
        built = [
            {"exam": record.exam, "generated_at": record.generated_at}
            for record in exports.all_exports().values()
            if record.generated_at and record.exam in self.exams
        ]
        for group in grouped(built, lambda row: "", lambda row: row["generated_at"]):
            self.add(
                "pdfs",
                group["stamp"].isoformat(),
                "",
                group["exam"],
                f"{plural(group['count'], 'PDF')} of {self.code(group['exam'])} built",
                "/admin?tab=pdfs",
                f"{group['exam']}:{group['first'].isoformat()}",
            )


class ActivityLog(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def get(self, request):
        wanted = [name for name in request.query_params.get("kind", ",".join(DEFAULT_KINDS)).split(",") if name]
        if not wanted or any(name not in KINDS for name in wanted):
            raise ValidationError({"kind": f"Use some of {list(KINDS)}."})
        limit = clamped_size(request, "limit", 60, MAX_LIMIT, "Use a whole number.")
        feed = Feed()
        steps = {
            "added": feed.questions_added,
            "verified": feed.questions_verified,
            "import": feed.import_jobs,
            "flagged": feed.flagged,
            "pdfs": feed.pdfs,
        }
        for name in wanted:
            steps[name]()
        entries = sorted(feed.entries, key=lambda entry: entry["when"], reverse=True)
        return Response(
            {
                "results": entries[:limit],
                "count": len(entries),
                "kinds": list(KINDS),
                "default_kinds": list(DEFAULT_KINDS),
            }
        )
