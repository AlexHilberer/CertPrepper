# imports/jobs

The lifecycle of one bulk import: REST views, access rules and the worker steps that process, review, commit and delete a job.

## Purpose

This package holds the REST views that create, start, review, commit and delete an import job, the rules about who may see and run it, and the worker functions that do the slow steps (process a document, apply bulk decisions, add the accepted questions, purge a deleted job). The overview of the whole flow is in [../README.md](../README.md).

## Where it fits

Part of the `imports` layer. It imports `core`, `store` (mainly `store.imports`, `store.files`), `catalog`, `accounts`, `questions` and `ai`, plus its sibling packages `formats`, `matching` and, lazily, `pdf`. It is imported by `imports/urls.py` (the views), by the management command `process_imports` (`processing`, `bulk`, `commit`), by `pdf/` (`processing.download`, `fail`, `stage_candidates`, `image_prefix`, `source_name`) and by `formats/` (`candidate`). The import of `pdf.job` inside `processing.process_document` is lazy because `pdf` imports this package back.

## Files

| File              | What it does                                                                                                                                                                                                                                                                                                                                                                |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `access.py`       | Who may see a job (`load_job`: owner or admin, deleting jobs look missing), stalled and abandoned detection, `start_deleting`, the per-person limit (`check_capacity`) and the JSON shape of a job (`job_data`).                                                                                                                                                            |
| `areas.py`        | `merged_areas`: the areas a replace load ends with (the file's names in the file's order; an exam area with the same name keeps its id, new names get new ids). Validation of a replace job uses them and the commit gives the exam that list after clearing it.                                                                                                            |
| `area_stage.py`   | `fill_missing`: the shared area stage; a ZIP question that names no area gets the exam's area the model picks (same call as the PDF sort), noted as "Area suggested"; a model failure leaves it without an area.                                                                                                                                                            |
| `auto_approve.py` | `run`: admin-only auto-approve; after processing it accepts every valid, complete candidate and discards repeats; the invalid and incomplete ones stay pending, or are discarded with `auto_reject` (which needs `auto_approve`, so the job ends `done` and nothing waits for a review), creates a proposed exam and queues the commit as the admin.                                                                                                                                                                                          |
| `bulk.py`         | `run_bulk`: the worker's bulk decisions ("accept every clean candidate", "discard very likely duplicates") with progress.                                                                                                                                                                                                                                                   |
| `candidate.py`    | `Candidate` (one question of an upload with its errors and issues) and `find_area`, `read_areas`, `read_panels` and `validated` (the area lookup, area list, panel dicts and editor validation both file readers use), and `AreasOnly` (lets a not yet created exam be validated).                                                                                          |
| `completeness.py` | `check`: the completeness gate (pictures are shown to it as `[PICTURE: alt]` markers, because it cannot see them); the assistant model Luna (batched strict-schema call, very tolerant prompt) flags questions with a severe defect (missing exhibit or answers, cut-off stem); they are discarded with the reason and can be restored by the person reviewing; a model failure flags nothing. |
| `panel_rescue.py` | `rescue`: the staging step after the completeness gate; a question the completeness check discarded and that has no case study or scenario is offered the file's and the exam's existing ones; Luna picks one, the check runs again with it attached, and only then the question is restored with a note (else it stays discarded).                                        |
| `commit.py`       | `run_commit`: adds the accepted candidates to the exam as Unverified questions (Verified by the admin with auto-approve; mode `replace` deletes the exam's questions and panels first and keeps the file's source numbers when they are unique), copies their pictures, creates panels, recounts and refreshes vectors.                                                     |
| `item_views.py`   | The review endpoints: item list with filters and previews, edit one candidate, set one decision, queue a bulk operation.                                                                                                                                                                                                                                                    |
| `new_exam.py`     | What a job says about its exam: existing exam or new exam details, provider choice, the uploader's area list, creating the exam and provider at commit.                                                                                                                                                                                                                     |
| `processing.py`   | Worker entry points `process_document` (ZIP path, PDF dispatch), `claim`, `stage_candidates` (validate, match, save items, set review), `purge` and `fail`.                                                                                                                                                                                                                 |
| `state.py`        | Writers for the stored job and item state: `assign` and `set_fields` (several job fields at once), `set_item_fields`, `set_decision_if_pending` (a decision made by hand is never overwritten) and `progress_every` (a progress callback that writes every 10th step).                                                                                                      |
| `upload_views.py` | Piece-wise upload: create the job, `PUT` a piece, `complete` the file; detects PDF or ZIP by magic bytes and refuses anything else (a plain JSON file included).                                                                                                                                                                                                            |
| `views.py`        | List and create jobs (also the single-request multipart upload of a small ZIP), start, retry, change exam, delete, commit; `begin`, `queue_job` and `restart_processing` helpers.                                                                                                                                                                                           |

## How it works

```mermaid
stateDiagram-v2
    [*] --> uploading: create
    uploading --> uploaded: complete
    uploaded --> processing: start
    processing --> review: candidates staged
    processing --> failed: error, or stalled
    failed --> processing: retry
    review --> processing: exam changed by an admin
    review --> committing: commit
    committing --> review: failure, or candidates still pending
    committing --> done: nothing pending
    uploading --> deleting: delete or abandoned
    review --> deleting: delete
    failed --> deleting: delete
    done --> deleting: delete
    deleting --> [*]: worker purges
```

Candidates have their own decision: `pending` becomes `accepted` or `discarded` (and back); an accepted one becomes `added` at commit. A candidate that no longer validates at commit goes back to `pending` in category `attention`.

**Job record.** `store.imports.ImportJob` holds `status`, `stage` (a human text of the current step), `done`/`total` progress, `error`, `warnings`, `counts`, `committer`, token counters, and the target: `exam` (slug) or `new_exam` (dict). Writes go through `imports.update_job`, an ETag-guarded read-modify-write.

**Guarded transitions.** `views.begin(job_id, expected, change)` moves a job out of one status in a single guarded update, so a double click cannot start or commit twice. It also refuses while `stage` is the bulk stage ("Updating the decisions"), so commit and bulk exclude each other. `queue_job` marks the job `failed` ("could not be queued") when sending the queue message fails, so nothing waits for a worker that was never told. Commit does the same on failure but puts the job back in `review`.

**Claiming.** `processing.claim(job_id, status, started)` succeeds only when the job still has that status and the stage "Waiting for a worker"; it then sets the stage to the started text. A second message for the same job finds the stage changed and does nothing.

**Model budget.** A job whose model calls meet the used-up monthly budget fails with `reason: "budget"` and a message that names the next reset date; `job_data` returns `reason`. `manage.py resume_budget_jobs` (run it weekly from the host's cron) queues such jobs again through `restart_processing` once the budget has reset, so the work already saved (PDF windows, answers, picture results) is not paid for twice.

**Stalled and abandoned jobs.** `job_data` reports a `processing` or `committing` job nobody touched for `stale_hours` as `failed`, because its worker is gone. `ImportRetry` accepts a failed job, a stalled `processing` job (processed again) or a stalled `committing` job (the commit is queued again and skips what was added). An upload that received no piece for `abandoned_after_minutes` (another person's: `foreign_abandoned_after_hours`) is sent for deletion when imports are listed; a failure there never fails the listing.

**Processing a ZIP.** `process_document` downloads the source blob to a temp file, `formats.archive.read_upload` returns the document and an image mapping, `formats.json_format.read_document` splits it into meta, panels, areas and raw questions, `formats.images.rewrite_all` stages each image to `imports/<job>/images/` one at a time, `ai.image_text.read_pictures` turns text-only pictures into Markdown, then `stage_candidates` runs.

**`stage_candidates`.** In order: the area stage (`area_stage.fill_missing`), validation with `json_format.translate`, attaching PDF source pages and picture notes, the completeness gate, the panel rescue, the closest 3 existing questions (`matching.duplicates.closest`, only for an existing exam), repeats inside the file (`within_file`), notes for candidates whose case study the exam already has, saving the rows, and setting the job to `review` with `counts`. A category is `attention` for any error, `duplicate` when the best score reaches `SIMILARITY_THRESHOLD`, else `clean`. If the embedding service is down the job still reaches review with the warning "Duplicate check was not available." for an existing exam.

**Review endpoints.** `GET items/` filters by decision and category (`FILTERS`), narrows by question type and text (this reads the documents), pages the result and returns for each candidate the draft, a preview in the question card shape (`matching.preview`), issues, errors and its matches as full question cards. `PATCH items/<i>/` stores an edited draft, re-validates it and recomputes its matches. `POST .../decision/` answers only `{index, decision}`; accepting a candidate with errors is refused. Item edits and decisions need the job in `review` (or `done` without a stage). `POST bulk/` counts what the operation covers, sets the stage and queues `{job, action: bulk, operation}` (202).

**Bulk.** `run_bulk` writes the decision of each pending candidate with one guarded update that only applies while the candidate is still `pending`, so a decision made by hand meanwhile wins. The stage is always cleared at the end.

**Commit.** `run_commit` runs as the committing person (stored in `ImportJob.committer`). `add_accepted` first copies the staged pictures the accepted questions use into `uploads` (`publish_images`; for a cut figure `publish_wide` also copies its roomier "wide" picture and records `store.images.store_crop_source`, which the crop editor reads through `GET /api/crop-source/?url=`). For each candidate it replaces the staged links, reuses a panel the exam already has when the text matches (`panel_match`), validates again, creates a missing panel once with an id derived from the job and panel key, reserves a number with retries, creates the question (with the file's `source_url`, kept for export only), copies the source pages (`questions.source_pages`) and marks the item `added`. An item stores its reserved number first, so after a crash `already_created` finds the question that was made instead of adding it again; every step is written so a rerun continues instead of duplicating. At the end it recounts the exam and refreshes vectors once. Any failure puts the job back in `review` with the reason in `error`.

**Replace and new exams.** `mode=replace`, `auto_approve` and `auto_reject` are accepted only from admins (`ImportStart`). A replace commit clears the exam's questions and panels only while the job's `cleared` flag is unset, so a resumed commit never clears twice; the exam then gets the merged areas (`areas.merged_areas`). A job can name a new exam (`exam_details`): code, title, provider (existing slug, or a proposed name) and optional area names (up to `max_given_areas`). Only an admin's commit creates the provider and exam (`ensure_provider`, `create_exam`); review validates against the proposed area names.

**Delete.** `start_deleting` marks the job `deleting` (hidden at once) and queues `{job, action: delete}`; `processing.purge` removes its blobs, its upload blocks, its items and finally the job row, in that order so an interrupted purge can be repeated. A running job that is not stalled refuses deletion. When the queue send fails the previous status is restored.

## Interfaces

- Routes are registered in `../urls.py`; the endpoint list is in [../README.md](../README.md).
- Queue messages sent here: `{job, action: "process"}` (`start`, `retry`, a changed exam), `{job, action: "commit"}`, `{job, action: "bulk", operation: "accept_clean"|"discard_duplicates"}`, `{job, action: "delete"}`.
- Settings read from `[imports]`: `max_upload_mb`, `multipart_max_mb`, `piece_mb`, `max_active_jobs`, `abandoned_after_minutes`, `foreign_abandoned_after_hours`, `stale_hours`, `max_given_areas`, `completeness_batch`, `completeness_snippet_chars`, `rescue_panel_chars`, `rescue_max_panels`.

## Tests

`backend/exams/tests/imports/` (`test_bulk_api.py`, `test_bulk_pieces.py`, `test_bulk_processing.py`, `test_bulk_commit.py`, `test_bulk_modes.py`, `test_area_stage.py`, `test_replace_areas.py`, `test_completeness.py`, `test_panel_rescue.py`, `test_exam_block.py`, `test_html_panels.py`, `test_process_imports.py`). Run `docker compose exec backend python manage.py test exams.tests.imports --parallel 4`.
