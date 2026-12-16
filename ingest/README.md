# ingest

The upload location for new question packages and the one command that imports them.

## Quick start

1. Start the stack (`deployment/local`).
2. Put new packages (`<provider>/<exam>/exam.json` plus `images/`) into `ingest/inbox/`.
3. Run `ingest/run.sh`.
4. Exit 0: everything new is imported and the inbox is empty. Exit 1: look at the output; the failed batch stays in `ingest/work/` and is tried again at the next run. Exit 75: another run is active.

## Purpose

New questions turn up now and then (your own notes, courses, a bank someone shares). This folder is the drop box for them and has little to do with the application itself: put packages into `inbox/`, start `run.sh`, and everything the question bank does not hold yet is imported. An orchestrating system only needs to call that one command.

## Where it fits

Outside the code layers. `run.sh` calls the backend command `manage.py upload_packages --skip-known` in the running compose stack of [`deployment/local`](../deployment/local/README.md), which mounts this folder read-only at `/ingest`. The skipping logic is in [`backend/exams/imports/known.py`](../backend/exams/imports/README.md).

## Files

| File                | What it does                                                                                           |
| ------------------- | ------------------------------------------------------------------------------------------------------ |
| `run.sh`            | The start command: moves the inbox into a work folder, imports it, deletes the work folder on success. |
| `tests/`            | `test_run.sh` checks `run.sh` against a stub backend.                                                  |
| `inbox/`            | The upload location; its contents are git-ignored (only `.gitkeep` stays).                             |

## How it works

1. **Drop.** Put packages into `inbox/` as `<provider>/<exam>/exam.json` plus `images/` (the format of [`exam_questions/`](../README.md), optional `providers.json` next to them). Copy a package under a name that starts with a dot and rename it when complete: entries starting with a dot are ignored.
2. **Start.** `ingest/run.sh` (the stack must be running). A second call while one runs exits with 75.
3. **Batch.** The inbox entries are moved into `work/<timestamp>/` (created by `run.sh`, git-ignored), so files dropped during a run wait for the next one.
4. **Import.** `upload_packages --skip-known --auto-approve --auto-reject --max-parallel 3 --admin system` finds each package's exam by its code or by the end of the folder name (a longer code does not create a second exam), drops every question the exam already holds, and loads the rest through the normal import pipeline. Known questions never reach a model. A question counts as known when its text, its answer key and its pictures (compared by content) match; a picture an earlier import turned into text is recognised through the cached reading, else the question is read again once. Existing questions are never changed; an edited question is usually discarded as "Already in the exam", so fix those in the app. The jobs belong to the user `system` (`INGEST_ADMIN`), which the backend creates at start without a usable password, so nobody can sign in as it. Questions that are invalid or incomplete are discarded (`--auto-reject`), so no job waits for a review, and each job that finishes `done` is deleted as soon as it is done, while the others still run. A package whose exam still has an unfinished job is skipped with a note, not an error.
5. **Clean up.** Exit 0 (everything imported or nothing to do) deletes the work folder. Any other exit keeps it, and the next run tries it first. The command exits non-zero when a job failed, an exam cannot be found unambiguously, an exam is deleted, an entry of the batch is not a package, or the wait times out (4 hours). A failing batch does not stop the later ones.

## Bank mode

`run.sh --bank` is the same job with another source: instead of `inbox/` it reads the whole bank folder `exam_questions/` (mounted at `/data`) and imports what the database does not hold yet, with the same `--skip-known` check. It moves and deletes nothing. Use it for a fresh system, and after files were added to `exam_questions/` (they are only files until imported; the app and the [sync](../sync/README.md) work on the database, so new files reach neither the app nor the second system before this run). Exams that are new to the database are loaded without the duplicate check.

## Interfaces

- **Command:** `ingest/run.sh [--bank]`. Exit codes: 0 done, 75 another run is active, others from the import.
- **Environment:** `INGEST_ADMIN` (default `system`), `INGEST_CMD` (replaces `docker compose … exec -T backend python manage.py`), `INGEST_MOUNT` (default `/ingest`), `INGEST_BANK` (default `/data`).

## Tests

`bash ingest/tests/test_run.sh`; the backend part is `exams.tests.imports.test_skip_known`.
