# Admin API

Reports for the Admin page of the app and the backup list with a button that queues a backup.

## Purpose

The area serves overall statistics, an activity log of what people did and the backup endpoints. Everything else an admin does (users, catalog, deleted items, PDFs, imports) is served by the area that owns the data and only requires the admin role there.

## Where it fits

It is on the fifth level of [`exams/`](../README.md), beside `practice`, `imports` and `exports`. It imports `config.system_config`, `store` and `accounts` (`IsAppAdmin`) only, and `exams/urls.py` is the only module that imports it. Backups themselves are made by [`backup/`](../backup/README.md).

## Files

| File | What it does |
|------|--------------|
| `activity_log.py` | `GET /api/admin/activity/`: a feed of added and verified questions, imports, flags and PDF builds, newest first, each entry with a link to where it can be handled. |
| `backups.py` | The backup endpoints: list the archives, queue a backup, delete an archive, download one. |
| `hidden_questions.py` | `GET /api/admin/hidden-questions/?exam=&limit=`: the questions people hid for themselves, most hidden first, with who hid them and when (admin only). |
| `user_analysis.py` | `GET /api/admin/user-analysis/` (one row per person: answers per mode, exam attempts, hidden questions, last visit) and `GET /api/admin/user-analysis/<user_id>/` (one person: answers per exam and mode, attempts, and the last 12 UTC months). Admin only. |
| `stats.py` | `GET /api/admin/stats/`: user counts by role, question totals, weekly activity, top contributors and reviewers, the review queue and the providers. |
| `urls.py` | The routes `admin/stats/`, `admin/activity/`, `admin/hidden-questions/` and `admin/backups/`. |

## How it works

**Statistics.** Question totals come from the denormalized `Exam.counts` of the live exams. "Imported" is the total minus the questions people submitted. Submitted and verified questions come from two table scans over the whole `questions` table (`created_by ne ''` and `verified_at ne ''`), skipping questions of deleted exams, so the numbers can differ from a raw table count. `activity` has one row per ISO week (Monday start, UTC) for the last `weeks_of_activity` weeks with the submitted and verified counts. Leaders are the top `leader_count` people by submitted or verified questions, ties broken by username. `review_queue` lists exams with unverified questions, most first. The stats and the activity log scan whole tables (questions, flags, imports, exports); they serve the admin page and are not meant for frequent polling.

**Activity log.** Kinds:

- `added`: questions people submitted, grouped per person, exam and 15-minute gap.
- `verified`: one entry per verified question.
- `import`: uploads that are not still uploading or being deleted.
- `flagged`: one entry per flag.
- `pdfs`: builds, grouped per exam and gap.

`?kind=` takes a comma list and answers 400 for an unknown kind; the default is every kind except `pdfs`, because the weekly rebuild produces many. `?limit=` defaults to 60 and is capped at `[activity] max_limit` (300). Each entry has `id, kind, when, user, user_name, exam, exam_code, text, link`; the response also returns `count`, `kinds` and `default_kinds`.

**User analysis.** It reads only records that exist: answer counts per mode from the `study` rows (counts have no dates), exam attempts by `taken_at` and hidden questions by their hide time, both bucketed by UTC month, and the last activity of an exam from `study.updated_at` and `progress.updated_at`. Practice and card answers therefore have no monthly counts; the months list shows, per month, the exams last changed there (a tag or note moves it too). Deleted exams are left out. Each call scans the whole `study` and `attempts` tables (the person's own rows for the detail), so it serves the admin page and is not meant for polling.

**Backups.**

- `GET` (never cached, `Cache-Control: no-store`) lists the newest 50 archives from the blob listing (metadata only, nothing is downloaded): `{stamp, created_at, size, rows, tables, images, bytes, includes_exports}`. It also returns the newest request record (with `archive_missing` true when its stamp is not in the listing), `schedule` (`BACKUP_SCHEDULE_TEXT`, default "Saturdays at 03:00 UTC") and `target` ("this storage account"). An unreadable one gives `backups: []` and an `error` text, never a 500.
- `POST` (body `{"include_exports": false}`) answers 409 while a request is queued or running and younger than `[backup] request_stale_seconds` (2 hours). The check is an atomic claim of the table row `lock/open` (an insert, or an ETag-guarded takeover of a finished or stale holder), so two simultaneous requests queue one message. Otherwise it stores a `queued` record and a message `{"id"}` in `backup-requests` and answers 202 `{request}`; the `run_backup_request` command does the work.
- `DELETE /<stamp>/` removes an archive: 204, 404 for a bad stamp; deleting an archive that does not exist is also 204.
- `GET /<stamp>/download/` streams the zip as an attachment (`application/zip`); 404 when missing.

```mermaid
sequenceDiagram
    participant Admin
    participant API as admin_api
    participant Table as lock/open row
    participant Queue as backup-requests
    participant Job as run_backup_request
    Admin->>API: POST /api/admin/backups/
    API->>Table: claim (insert or ETag takeover)
    Table-->>API: claimed
    API->>Queue: message with the request id
    API-->>Admin: 202 with the request
    Queue->>Job: message
    Job->>Job: write the archive, update the request
```

## Interfaces

Every endpoint needs a signed-in admin (`IsAuthenticated` and `IsAppAdmin`), under `/api/`:

- `GET admin/stats/`
- `GET admin/activity/?kind=added,verified&limit=60`
- `GET admin/user-analysis/` and `GET admin/user-analysis/<user_id>/`
- `GET` and `POST admin/backups/`, `DELETE admin/backups/<stamp>/`, `GET admin/backups/<stamp>/download/`

Settings in [`../../config/system.toml`](../../config/README.md): `[activity] group_gap_minutes, max_limit`, `[stats] weeks_of_activity, leader_count` and `[backup] request_stale_seconds`.

## Tests

`../tests/admin_api/` covers the statistics, the activity log and the backups.

```bash
docker compose exec backend python manage.py test exams.tests.admin_api --parallel 4
```
