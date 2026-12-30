# sync

The daily job that keeps this system and a second one (the peer, for example the Azure edition) in step.

## Quick start

1. One time: copy `.env.example` to `.env` and fill in the peer's Azure storage account and the service principal (with the three data roles on it) the plug-in uses. Nothing else is needed: the plug-in is in `peer/`, the Azure repository is not required.
2. Start the local stack (`deployment/local`).
3. Run `sync/run.sh`. It is a dry run: it exports both systems, compares them and prints what it would do, and changes nothing.
4. Happy with the report? Run `SYNC_APPLY=1 sync/run.sh` (or set `SYNC_APPLY=1` in `.env`). An orchestrator only needs this one command once a day.
5. Exit 0: done. Exit 1: a step failed, nothing is half-remembered; run it again. Exit 75: another run is active.

## Purpose

New and edited questions, exams, providers and areas are collected on both systems. The job copies what one side lacks to the other, in both directions, never creates a duplicate, and keeps the question banks the same. It has little to do with the application itself, so it lives beside [`ingest/`](../ingest/README.md).

## Where it fits

Outside the code layers. `run.sh` calls `manage.py peer_sync` in the running compose stack (this system) and in a container built from this backend and `peer/` (`docker-compose.yml`); the rules are in [`backend/exams/peersync/`](../backend/exams/peersync/README.md). Both sides exchange files through `work/`, which the local backend mounts at `/sync-work`.

## Files

The settings are in `.env.example`; copy it to `.env` (git-ignored).

| File | What it does |
| --- | --- |
| `run.sh` | The start command: backs up this system (unless `SYNC_BACKUP_LOCAL=0`) and the peer (apply only), exports, compares, applies, remembers the agreement. |
| `docker-compose.yml` | The `peer` service: this repository's backend plus the plug-in of `peer/`, pointed at the peer's storage. |
| `peer/` | The Azure storage plug-ins (`exams_azure`: tables, blobs, queues, credential), their requirements and the Dockerfile that adds them to the backend image. They are a copy of the Azure edition's files; update them when those change. |
| `tests/` | `test_run.sh` checks `run.sh` against stub systems. |
| `work/` | The exchange folder; the snapshots in it hold user data and are deleted when the run ends. |

The sync compares the databases of both systems, not the files in `exam_questions/`. Import new files first with [`ingest/run.sh --bank`](../ingest/README.md), then run the sync.

## What happens to conflicts

- The same question on both sides is recognised by its text, pictures and answers, not by its number. A question new on one side is copied with a free number on the other side.
- The first run keeps both versions of a number with different content (the report counts them as `differs_no_base`).
- Edited on both sides since the last run: the newest edit wins, and the older version appears as a **Sync conflict** in the review area of the side that lost, with the proposed text next to the current one. A maintainer accepts (the old text returns) or denies it; no conversation is opened.
- Finished PDF exports are synced too: one only a side has is copied, and when both have it, the newer one (`generated_at`) replaces the older. PDFs built for one person and anything over 100 MB stay out; PDFs are never deleted by the sync.
- Users and everything a person owns (progress, answers, notes, exam attempts, flags) are not synced.
- Settings of exams and providers (description, URL, level, areas, logo, retired and so on) are synced too; on a change at both sides, and for settings that differ at the first run, `SYNC_WINNER` decides (`remote` by default, or `local`); a value the winner lacks, such as a missing logo, is taken from the other side.
- A question or exam deleted on one side is deleted on the other at the next run, unless it was edited there since the last run (then it is copied back). A run that would delete more than `SYNC_MAX_DELETES` questions (default 50) stops with an error, which protects against a half-read export.
