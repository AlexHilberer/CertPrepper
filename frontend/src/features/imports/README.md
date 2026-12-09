# Imports feature

The screens for bulk import of questions from a PDF or a ZIP: upload, details, processing, review and commit.

## Purpose

The screens for bulk import of questions: upload a PDF or a ZIP (the questions as JSON, optionally with pictures), choose the exam, wait while the server reads and compares the questions, review every candidate (accept, discard, edit, change its area), then add the accepted ones as Unverified questions. Any signed-in user can import into an existing exam; creating a new exam or provider needs an admin's commit.

## Where it fits

A feature folder of the frontend. It imports `shared/`, `domain/` (`QuestionCard`, `SourcePages`, `questionTypes`, `draftConvert`, `similarity`) and, by the dependency rule's exception, `features/question-form` (the editor's form parts, `SimilarPanel`, `SectionCard`, and the assistant). It imports no other feature. Routes (declared in `app/App.jsx`):

| Route            | Component                                               |
| ---------------- | ------------------------------------------------------- |
| `/import`        | `Imports`: upload card and the person's list of imports |
| `/import/:jobId` | `ImportJob`: one import, the step it is in              |

The user menu links to `/import`. The server side lives in `backend/exams/imports`; the worker that does the reading and committing runs as `process_imports` (compose service `import-worker`).

## Files

| File                      | What it does                                                                                                                                                                                                                                                                                         |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Imports.jsx`             | The upload page: drop zone, upload through `uploadPieces`, leave warning, example ZIP link, the list of the person's imports with delete.                                                                                                                                                            |
| `DropZone.jsx`            | Drop or choose a file; while sending it turns into a progress card with megabytes sent, "Keep this browser tab open" and Cancel.                                                                                                                                                                     |
| `uploadPieces.js`         | Sends a file in pieces with retries (up to 6 tries, pauses of 1 to 16 s on network errors, 429 and 5xx) and progress.                                                                                                                                                                                |
| `DeleteImportDialog.jsx`  | The confirmation for deleting an import, used by the list and the job page.                                                                                                                                                                                                                          |
| `ImportJob.jsx`           | One import: header with status, steps, warnings, polling every 3 s while running, retry for failed jobs (a failure from the monthly model budget is shown as a notice that the import carries on by itself), delete.                                                                                 |
| `ImportSteps.jsx`         | The step bar: Upload, Details, Processing, Review.                                                                                                                                                                                                                                                   |
| `ImportDetails.jsx`       | Step 2: exam (existing or new) and, for a PDF, the areas of a new exam; admins also get the options Approve every question automatically and Replace the questions of this exam, each confirmed in a dialog before the start request; starts processing.                                             |
| `startOptions.js`         | Pure logic for the start options: the admin-only ones (auto-approve, replace) with their confirmation text, and "add only new questions" (anyone, existing exam, not with replace): request fields.                                                                                                  |
| `ExamChoice.jsx`          | Existing or new exam fields (`ExamFields`) and the areas list (`AreasField`).                                                                                                                                                                                                                        |
| `examChoice.js`           | Pure logic for those fields: form state from a job, readiness, request body, whether a change repoints the import.                                                                                                                                                                                   |
| `AreaList.jsx`            | Editable list of area names with reorder and remove.                                                                                                                                                                                                                                                 |
| `ExamChangeDialog.jsx`    | (`FormDialog`) Admins change provider, code or exam of an import in review.                                                                                                                                                                                                                          |
| `TaskProgress.jsx`        | Spinner, text and progress bar for running work.                                                                                                                                                                                                                                                     |
| `ImportReview.jsx`        | Step 4: filter tabs, type, text and page-size filters (URL state through `useUrlParams`; a changed filter or page hides the old candidates behind the spinner, a reload after a decision keeps them), candidate list, bulk buttons, sticky commit bar.                                               |
| `CandidateCard.jsx`       | One candidate: preview, issue chips, closest existing questions and source pages beside it, Add, Edit, Discard, area picker.                                                                                                                                                                         |
| `CandidateEditDialog.jsx` | (`FormDialog`) Fixes a candidate with the shared `QuestionForm` (compact, assistant inline), a Discard button and `editImportItem`; the candidate's case study or scenario stays as it was.                                                                                                          |
| `CompareDialog.jsx`       | A candidate and one existing question side by side, built on `QuestionCompareDialog`.                                                                                                                                                                                                                |
| `importStatus.js`         | Pure logic: the edit dialog's draft and submission (`candidateDraft`, `candidateSubmission`), status labels, the exam label (`examLabel`), filters, issue chips, optimistic counts for decisions and bulk actions, which tab a candidate belongs to, `isBudgetPause`, step of a job, upload wording. |
| `importHelp.js`           | The texts behind the "?" tips: upload kinds, only new, replace, auto-approve and reviewing questions.                                                                                                                                                                                                |

## How it works

```mermaid
flowchart LR
  up[Upload pieces] --> det["Details: choose exam"] --> proc["Processing (worker)"] --> rev[Review] --> com["Commit (worker)"] --> done[Done]
  proc -.->|"failed: retry"| proc
  com -.->|"failure: back to review"| rev
```

```mermaid
sequenceDiagram
  participant B as Browser
  participant S as Server
  B->>S: POST /api/imports/ filename, size
  loop each piece, up to 6 tries
    B->>S: PUT pieces/n/
  end
  B->>S: POST complete/ pieces
  B->>S: POST start/ exam choice
  loop every 3 s while processing or committing
    B->>S: GET /api/imports/id/
  end
```

- Upload: the file travels in pieces, and commit and bulk actions are queued rather than awaited, because a reverse proxy may limit how long a request lasts and how large it is. Only `.pdf` and `.zip` files are accepted. `POST /api/imports/` `{filename, size}`, then `PUT /api/imports/<id>/pieces/<n>/` for each piece, then `POST .../complete/ {pieces}`. A failed or cancelled upload deletes the import. A job without a piece for 2 minutes is listed as Interrupted.
- Start: `POST .../start/` with the exam choice. A PDF into a new exam must list its areas. Processing and commit are queued and run in the worker, so the page polls `GET /api/imports/<id>/` every 3 seconds while the job is `processing`, `committing` or in review with a bulk stage.
- Review: tabs Needs attention, Possible duplicates, Clean, Reveal only, Incomplete (questions a completeness check discarded, with the reason; Restore returns one to pending), To add, Discarded, Added (the first with questions opens; Reveal only never first). The tab, page, size, type and search text are in the URL. A decision or a change of area is applied at once with `optimistically` and rolled back on failure; the counts are updated locally (`applyDecision`, `applyCategory`).
- Bulk buttons (accept clean, discard duplicates) only queue work (202); the review applies the result to the visible page immediately and stays usable while the worker finishes.
- Commit: `POST .../commit/` queues it; the commit bar shows progress and the job ends as Done, or returns to review with the reason.
- Closest existing questions (`MatchCard`, `CompareDialog`) and the source pages of PDF candidates (`SourcePages`) sit beside the question, stacked below 1000 px.

## Interfaces

Calls the `/api/imports/` family: create, pieces, complete, start, job, items (with `filter`, `page`, `page_size`, `type`, `q`), item edit and decision, bulk, exam change, retry, commit, delete. Analytics events: `import_started`, `import_uploaded`, `import_committed`. The example file `frontend/public/certprepper-questions-example.zip` is linked from the upload page.

## Tests

Vitest tests next to the files: `examChoice.test.js`, `importStatus.test.js`, `startOptions.test.js`, `uploadPieces.test.js`. Run `docker compose exec frontend npm test`. UI checks (`frontend/uicheck/run.sh <name>`, backend with `AUTH_MODE=local`): `imports` (upload card, leave warning, list and details layout), `review_flows` (decisions and queued bulk with delayed and failing requests), `review_layout` (matches and pages beside the question, compare dialog), `import_dialog` (the edit dialog scrolls and shows the assistant), `crop_import` (picture crop in the edit dialog), `helper`, `mobile`.
