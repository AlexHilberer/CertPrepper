# imports

Bulk import of questions: a PDF of your own notes or questions, or a ZIP is turned into reviewable candidates by a worker, and the uploader's accepted candidates become Unverified questions.

## Purpose

This package brings questions into the system in bulk. One pipeline serves users in the app and the initial bank load (`manage.py upload_packages`, an admin loading packages with auto-approve). Someone uploads a PDF of their own notes or questions, or a ZIP (a JSON file in the public question format plus pictures), a worker turns it into candidates, the uploader decides per candidate (add, discard, edit), and an accepted candidate becomes an Unverified question of an exam. Users, maintainers and admins use it through `/api/imports/`; the worker (`manage.py process_imports`) does the slow work. Only PDF and ZIP uploads are accepted.

## Where it fits

Layer `imports` of the backend. Layer order: `core` -> `store` -> `ai`, `accounts` -> `catalog` -> `questions` -> `practice`, `imports`, `exports`, `admin_api` -> `assistants` -> `media` -> `urls.py`. This package may import `core`, `store`, `ai`, `accounts`, `catalog` and `questions`; nothing in `practice`, `exports`, `admin_api`, `assistants` or `media` imports it. It is imported by `exams/urls.py` (through `imports/urls.py`) and by the management commands `upload_packages`, `process_imports` and `archive_pdfs`. `tests/architecture/test_layers.py` fails on an upward import.

Sub-packages: [jobs](jobs/README.md) (job state machine, views, worker steps), [formats](formats/README.md) (ZIP and JSON readers), [matching](matching/README.md) (duplicate and panel matching), [pdf](pdf/README.md) (the PDF pipeline), [evaluation](evaluation/README.md) (compares models on the PDF steps).

The worker is the management command `process_imports`, which polls the queues `import-jobs`, `import-commit` and `import-embed`.

## Files

| File      | What it does                                                                                                                       |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| `known.py` | Recognises the questions of a package an exam already holds (text plus pictures, no model) and writes a package without them; finds the exam of a package by code or folder name. |
| `walk.py` | `walk_strings(value, change)`: a copy of nested lists and dicts with `change` applied to every text (used to rewrite image links). |
| `urls.py` | The routes under `/api/imports/` (list, create, pieces, complete, start, exam, retry, commit, items, decision, bulk).              |

## How it works

```mermaid
flowchart TB
    U["Upload in pieces<br/>complete: PDF or ZIP by magic bytes"] --> S["start: exam or new exam<br/>message on import-jobs"]
    S --> AG["worker: process_document"]
    AG -->|zip| Z["read ZIP, stage pictures,<br/>read text in pictures"]
    AG -->|pdf| P["pdf pipeline: windows, stitch,<br/>answers, convert"]
    Z --> ST["stage_candidates"]
    P --> ST
    ST --> A["area stage"] --> C["completeness gate"] --> R["panel rescue"] --> D["duplicate matching<br/>and repeats in the file"]
    D --> RV["status review: one candidate per row"]
    RV -->|"bulk or decisions"| RV
    RV -->|commit| Q["message on import-commit"] --> CM["commit: add accepted<br/>as Unverified"]
    CM --> E["exam recounted,<br/>embeddings refreshed once"]
    CM --> DONE["status done, or review if some are pending"]
```

1. **Upload.** Every file is sent through the API in pieces of at most 8 MB (the page sends 4 MB), so every request stays short and a failed piece can be retried alone. The job starts as `uploading`; `complete` commits the blocks to `imports/<job>/source`, detects the kind by magic bytes (`PK` is a ZIP, `%PDF-` a PDF, anything else is refused) and moves the job to `uploaded`. One multipart `POST` also accepts a ZIP of up to 25 MB.
2. **Start.** `start` stores the target: an existing `exam` slug, or a `new_exam` (provider from the list or a proposed `provider_name`, code, title, optional areas). A PDF for a new exam must list its areas. The job becomes `processing` with stage "Waiting for a worker" and a message goes to `import-jobs`.
3. **Process.** The worker claims the job (the stage must still be "Waiting for a worker", so two workers cannot both take it). A ZIP is read deterministically; a PDF goes through the model pipeline. Both end in `processing.stage_candidates`, which fills missing areas, validates with the editor's rules, runs the completeness gate and the case-study rescue, finds the closest existing questions and repeats inside the file, saves one `importitems` row per candidate and sets the job to `review`.
4. **Review.** A candidate's category is `attention` when invalid, `duplicate` when its best match reaches the similarity threshold, else `clean`. Its decision is `pending`, `accepted`, `discarded` or `added`. Candidates can be edited, decided one by one or decided in bulk ("accept every clean candidate", "discard very likely duplicates").
5. **Commit.** `commit` queues the work (202). The worker re-validates every accepted candidate, copies its staged pictures to `uploads`, creates panels and questions as Unverified, then recounts the exam and refreshes embeddings once. The job is `done` when nothing is pending, else back in `review`.

Job statuses: `uploading`, `uploaded`, `processing`, `review`, `committing`, `done`, `failed`, `deleting` (never shown). The state diagram is in [jobs/README.md](jobs/README.md). Queue messages are JSON `{job, action}` (`process`, the default, `delete`, `bulk` with `operation`, `commit`) and `{action: embed, exam, number}` for duplicate-search vectors. A message handled twice is dropped, never retried, because processing is not safe to repeat blindly.

**Package load.** `manage.py upload_packages <folder>` loads packages (`<provider>/<exam>/exam.json` in the public format plus `images/`, and an optional `providers.json`) as one ZIP job each, as an admin, through the same worker steps. With `--auto-approve` every valid candidate is accepted and committed without review. A new exam is created from the package's `exam` block; an existing exam is skipped unless `--replace`, which deletes its questions and loads the package fresh. When every question has a distinct `source_number`, a replace or a load into an empty exam keeps those numbers, so a restore from `export_packages` keeps question numbers. Questions that fail validation or the completeness gate stay pending and the job ends in `review`, with auto-approve switched off for the rest. Questions of a bank load are Verified with `loaded_by` set to the admin; `created_by`, `verified_by` and `verified_at` stay empty, so the stats count them as imported and the activity feed stays free of bulk rows.

**Who may do what**

| Action                                                                                                                   | Who                                                             |
| ------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------- |
| Upload, review, edit, commit into an existing exam                                                                       | the owner of the job, or any admin (anyone else gets 404)       |
| More than `max_active_jobs` (3) imports in flight (`uploading`, `uploaded`, `processing`, `committing`)                  | admins only; others are refused                                 |
| Commit that creates a new exam (and a new provider); `mode=replace`; `auto_approve`; `auto_reject`; changing the exam of a reviewed job | admins only                                                     |
| Mark a candidate retired at commit                                                                                       | maintainers of that exam (the file's flag is ignored otherwise) |

**Skip known (`--skip-known`).** `upload_packages --skip-known` first drops, without a model, the package questions the exam already holds (`known.py`), writes a package of the rest and loads only that; it implies `--only-new` for existing exams, waits for the jobs and exits non-zero when a job failed or a package could not be started. [`ingest/`](../../../ingest/README.md) wraps it.

**Only new questions.** A job with `only_new` (the start call, or `upload_packages --only-new`) discards candidates that duplicate a question of the exam or an earlier one of the file, with the note "Already in the exam". It cannot be combined with replace, and when the duplicate check cannot run the job fails instead of adding everything. The check is a similarity score, not equality, so a near-copy can score just under the threshold.

**Design decisions**

- **Everything through the API in pieces, no SAS links.** One path serves PDF and ZIP, with retries per piece, and the blob store stays closed to browsers.
- **Deterministic orchestration, bounded model roles.** A fixed pipeline calls the model for one narrow task each (read a window, look up an answer, convert a question, sort into areas, check completeness). Each model result is stored, so a repeated run skips finished work.
- **Nothing the model produces goes live.** Candidates sit in staging until a person adds them, and added questions are Unverified.
- **Slow work runs in a worker.** Commit, bulk decisions and delete only queue a message and return at once; progress shows in `stage`, `done` and `total` on the job.
- **PDF text is untrusted.** The model has no tools and only fills strict schemas; poppler runs with a bare environment, timeouts, and page-count and page-size limits.
- **Embedding messages share the queue.** Bulk operations refresh embeddings in batches (`embeddings.refresh_exam`) and one worker run handles up to `embed_messages_per_run` (50) embed messages in a row.

## Interfaces

- **Endpoints** (under `/api/`, login required): `GET/POST imports/`, `GET/DELETE imports/<id>/`, `PUT imports/<id>/pieces/<n>/`, `POST imports/<id>/complete/`, `POST imports/<id>/start/`, `PATCH imports/<id>/exam/`, `POST imports/<id>/retry/`, `POST imports/<id>/commit/`, `GET imports/<id>/items/` (`filter` = all, attention, duplicate, clean, reveal, incomplete, accepted, discarded, added; `type`, `q`, paging), `PATCH imports/<id>/items/<i>/`, `POST imports/<id>/items/<i>/decision/`, `POST imports/<id>/bulk/`. Staged pictures and page renders are served by the `media` package at `imports/<id>/images/<name>` and `imports/<id>/pages/<n>/`.
- **Tables:** `imports` (partition `job`, one row per job) and `importitems` (partition = job id, row = zero-padded index); records in `store/imports.py`.
- **Container `imports`:** `<job>/source`, `<job>/images/`, `<job>/pages/`, `<job>/windows/`, `<job>/answers/`, `<job>/wide/`, `archive/<job>/`.
- **Queues:** `import-jobs`, `import-commit`, `import-embed`.
- **Settings:** `[imports]`, `[duplicates]`, `[pdf]` in `backend/config/system.toml` (upload size 900 MB, multipart 25 MB, `max_active_jobs`, `abandoned_after_minutes`, `stale_hours`, `max_given_areas`, `embed_messages_per_run`). Environment: `FOUNDRY_ENDPOINT` (`fake` for development), `FOUNDRY_PDF_DEPLOYMENT`, `FOUNDRY_ASSISTANT_DEPLOYMENT`, `FOUNDRY_EMBEDDINGS_DEPLOYMENT`.
- **Tracing:** the stages (pictures, areas, completeness, panel rescue) run inside `certprepper.stage.*` spans.
- **Commands:** `upload_packages`, `process_imports --once|--forever`, `archive_pdfs`.

## Tests

`backend/exams/tests/imports/` (API, pieces, JSON and v2, processing, commit, duplicates, panel matching, PDF stages, worker). Run `docker compose run --rm --no-deps backend python manage.py test exams.tests.imports --parallel 4` from `deployment/local` with the postgres service up.
