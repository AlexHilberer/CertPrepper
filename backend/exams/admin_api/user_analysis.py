"""The admin's view of what each person studies: exams, modes and months, from the records that exist."""

from datetime import datetime, timezone

from django.http import Http404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from exams.accounts.permissions import IsAppAdmin
from exams.core.clock import utc_now
from exams.store import attempts as attempt_store
from exams.store import catalog, progress
from exams.store import study as study_store
from exams.store import users as user_store

MODES = ("practice", "exam", "cards")
MONTHS = 12


def month_of(iso_text):
    return datetime.fromisoformat(iso_text).astimezone(timezone.utc).strftime("%Y-%m")


def last_months(count=MONTHS):
    """The last `count` UTC months as `YYYY-MM`, newest first."""
    today = utc_now()
    year, month = today.year, today.month
    found = []
    for _ in range(count):
        found.append(f"{year:04d}-{month:02d}")
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return found


def answers_of(study, mode):
    """[good, partial, wrong] over every question of one mode."""
    totals = [0, 0, 0]
    for entry in study.questions.values():
        for position, count in enumerate(entry.get(mode) or ()):
            totals[position] += count
    return totals


def hidden_by_month(studies):
    found = {}
    for study in studies:
        for when in study.hidden.values():
            month = month_of(when)
            found[month] = found.get(month, 0) + 1
    return found


class UserAnalysisList(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def get(self, request):
        live = {exam.slug for exam in catalog.list_exams()}
        people = {
            user.id: {
                "id": user.id,
                "name": user.shown_name,
                "email": user.email,
                "role": user.role,
                "last_seen_at": user.last_seen_at or None,
                "exams_count": 0,
                "answers": dict.fromkeys(MODES, 0),
                "attempts": 0,
                "hidden": 0,
            }
            for user in user_store.list_users()
        }
        for study in study_store.all_studies():
            person = people.get(study.user)
            if person is None or study.exam not in live:
                continue
            person["hidden"] += len(study.hidden)
            used = False
            for mode in MODES:
                total = sum(answers_of(study, mode))
                person["answers"][mode] += total
                used = used or total > 0
            person["exams_count"] += used
        for attempt in attempt_store.all_attempts():
            if attempt.user in people and attempt.exam in live:
                people[attempt.user]["attempts"] += 1
        return Response({"results": sorted(people.values(), key=lambda person: person["name"].lower())})


class UserAnalysisDetail(APIView):
    permission_classes = [IsAuthenticated, IsAppAdmin]

    def get(self, request, user_id):
        user = user_store.get_user(user_id)
        if user is None:
            raise Http404
        exams = {exam.slug: exam for exam in catalog.list_exams()}
        studies = [study for study in study_store.studies_of_user(user_id) if study.exam in exams]
        started = {item.exam: item.updated_at for item in progress.list_progress(user_id)}
        attempts = [item for item in attempt_store.attempts_of_user(user_id) if item.exam in exams]
        attempts_of = {}
        for attempt in attempts:
            attempts_of.setdefault(attempt.exam, []).append(attempt)
        rows = []
        for study in studies:
            last_active = max(study.updated_at, started.get(study.exam, ""))
            rows.append(
                {
                    "exam": study.exam,
                    "exam_code": exams[study.exam].code,
                    "provider": exams[study.exam].provider,
                    "answers": {mode: answers_of(study, mode) for mode in MODES},
                    "attempts": len(attempts_of.get(study.exam, [])),
                    "last_active": last_active or None,
                }
            )
        for slug in attempts_of.keys() - {study.exam for study in studies}:
            rows.append(
                {
                    "exam": slug,
                    "exam_code": exams[slug].code,
                    "provider": exams[slug].provider,
                    "answers": {mode: [0, 0, 0] for mode in MODES},
                    "attempts": len(attempts_of[slug]),
                    "last_active": max(item.taken_at for item in attempts_of[slug]),
                }
            )
        rows.sort(key=lambda row: row["last_active"] or "", reverse=True)
        attempts_by_month, hidden = {}, hidden_by_month(studies)
        for attempt in attempts:
            month = month_of(attempt.taken_at)
            attempts_by_month[month] = attempts_by_month.get(month, 0) + 1
        active = {}
        for row in rows:
            if row["last_active"] and any(sum(row["answers"][mode]) for mode in ("practice", "cards")):
                month = month_of(row["last_active"])
                active[month] = active.get(month, 0) + 1
        months = [
            {
                "month": month,
                "attempts": attempts_by_month.get(month, 0),
                "hidden": hidden.get(month, 0),
                "last_active_exams": active.get(month, 0),
            }
            for month in last_months()
        ]
        return Response({"id": user.id, "name": user.shown_name, "exams": rows, "months": months})
