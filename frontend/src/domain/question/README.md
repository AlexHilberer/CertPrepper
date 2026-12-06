# question

Everything to show, answer, grade, flag and describe a single question, shared by every screen that displays one.

## Purpose

The pieces to show, answer, grade, flag and describe a single question: the card with its renderers, the grading rules, the drag and drop rules, flag and retire dialogs, the source pages of a PDF candidate, similar-question logic and the conversion between an editor draft and an API question.

## Where it fits

Part of `domain/`: it imports `shared/` and `domain/` only. Used by practice, exam mode, review, imports, the editor and the question form (all through `QuestionCard`, `questionTypes.js` and `draftConvert.js`), by admin, review and statistics (`QuestionPanel`) and by catalog (`questionTypes.js`). Styles: `styles/domain/question.css`.

## Files

| File                        | What it does                                                                                                                                                                                                                                                  |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `FlagReason.jsx`            | The reason and link of one flag, as written by the person who flagged.                                                                                                                                                                                        |
| `QuestionCard.jsx`          | One question: header chips (and the question number first when `showNumber` is set), stem, the renderer for its type, Check answer / Show solution, result, the Notes button once answered (`study.note` or `note`), explanation, flags, edit and delete.                                                                                                                       |
| `ContextPanel.jsx`          | A collapsible case study or scenario text shown above its questions.                                                                                                                                                                                          |
| `FlagActions.jsx`           | Flag, retire and reactivate buttons of a card. The Flag button is highlighted while the person has an open flag on the question (a maintainer's answer removes it) and stays usable for another flag.                                                         |
| `HideQuestionDialog.jsx`    | The popup of the Hide button of a question in a study mode: hide it for yourself, or, only for maintainers and admins, delete it for everyone.                                                                                                                |
| `FlagDialog.jsx`            | The dialog that sends a flag (retired, wrong answer, other, with a reason and optional link) for a question.                                                                                                                                                  |
| `useQuestionFlags.jsx`      | A person's own flags of one exam plus the flag dialog; `cardProps(question)` gives a `QuestionCard` its `myFlags` and `onFlag`. Used by practice, index cards and the exam review.                                                                            |
| `returnUrl.js`              | `returnUrl(location, number)`: the current page with `focus=<number>`, so the editor returns to the question that was edited.                                                                                                                                 |
| `QuestionPanel.jsx` | One dialog for looking at a question: header chips, the question given or loaded when the panel opens (`load`, with a spinner and retry), a `children` render for extra blocks above the card, `footer` buttons, the revealed card unless `isRevealed={false}`. Used by statistics, the maintenance list, the deleted tab and the duplicate check. |
| `QuestionWithSource.jsx`    | A question with the PDF pages it was read from beside it, when a maintainer still has to check it, and the earlier version note when the verifier changed it.                                                                                                 |
| `PreviousVersion.jsx`       | The note on a question the verifier changed: what changed, a button for the side-by-side dialog and (maintainers) a way to restore the earlier version.                                                                                                       |
| `QuestionCompare.jsx`       | Two questions side by side (stacked on a phone), read-only; `showChanges` names the changed fields. Also used inline by the question form.                                                                                                                    |
| `QuestionCompareDialog.jsx` | `QuestionCompare` in a dialog with optional extra footer actions; used by the earlier-version view and the import compare.                                                                                                                                    |
| `shuffleOptions.js`         | Repeatable answer-option shuffle by seed and question (`shuffleQuestion`: choices, dropdown options and, without a text template, the order of the dropdowns, drag items, statement rows; code dropdowns stay as authored; `newSeed`), and the conversion of a picked answer between the shown and the original order (`toStoredResponse`, `fromStoredResponse`); used by practice, index cards and exam mode. |
| `readOnly.js`               | `readOnlyQuestion`: the question with edit, delete and verify turned off, for every read-only card.                                                                                                                                                           |
| `changes.js`                | `changedFields` (what differs between two versions) and `previousVersion` (the stored earlier version shaped like a question).                                                                                                                                |
| `RetireDialog.jsx`          | Retires a question with an optional reason that users will see.                                                                                                                                                                                               |
| `SourcePages.jsx`           | The pages of the PDF a candidate was read from, as thumbnails with a bigger view on click; `importPages` builds the page URLs of an import job.                                                                                                               |
| `draftConvert.js`           | Editor draft to API submission and payload, API question to draft, and a draft to a displayable question for the live preview; `emptyDraft`, `EMPTY_PAYLOAD`, `LETTERS`.                                                                                      |
| `dragDrop.js`               | Pure rules for drag and drop: moving an item between slots, tap-to-place, and detection of ordering questions.                                                                                                                                                |
| `flags.js`                  | Flag kinds, labels and outcome tones, text limit, validation of a flag and of a maintainer's answer to a flag.                                                                                                                                                |
| `grading.js`                | Expected answers per type, an empty response, whether a response counts as answered, and the grade `{ correct, total }`.                                                                                                                                      |
| `pagesLabel.js`             | "p. 12", "pp. 12-14" or "pp. 4, 7-8" from a list of page numbers.                                                                                                                                                                                             |
| `StatusChips.jsx`           | `StatusChip`: the Verified (green) or Unverified (red) chip of a question.                                                                                                                                                                                    |
| `questionTypes.js`          | Labels and descriptions of the question types, context and case study / scenario (`PANEL_KIND_LABELS`) labels; an ordering is labelled "Ordering".                                                                                                            |
| `similarity.js`             | Logic for the duplicate search of the editor: the request body, a stable key, thresholds, match bands and the reducer of the search state.                                                                                                                    |
| `renderers/`                | One component per question type plus `Template`, `AnswerRows` and `AnswerSelect`, and `renderers.js`, the type-to-component map.                                                                                                                              |

## How it works

```mermaid
flowchart LR
  note["PreviousVersion note: what changed"] --> dlg[QuestionCompareDialog]
  dlg -->|"maintainer: Restore"| api["api.restoreQuestion(id, version)"]
  api --> back[onRestored: the list reloads]
```

- The card's `<article>` has `id="question-<number>"`, the anchor the runner scrolls to.
- `QuestionCard` keeps the response in state (`emptyResponse` by type) and picks `RENDERERS[question.type]`. "Check answer" reveals the result (`gradeQuestion`) once something is answered; a single-choice question reveals as soon as one choice is picked. `onChecked(question, result, response)` reports a graded check, but not for a response restored from saved progress. `isRevealedByDefault` reveals all cards (maintenance views); the explanation is a native `<details>`, open only when `isExplanationOpen` is set (practice and exam results keep it closed for small screens, maintenance, flags, import and editor views open it).
- Editing: when the question allows it (`can_edit`, `can_delete`), the card shows an edit link (`editUrl`) and a Hide button (study modes; its popup also offers the delete for everyone to maintainers) or a Delete button (maintenance lists); delete is optimistic (`onDeleting`, `onDeleteFailed`, `onDeleted`) and sends the question's `version` so a changed question answers 409.
- Renderers: `MultipleChoice` (radio or checkbox group), `Dropdown` and `DragDrop` (both can render a `Template` with `{{id}}` placeholders replaced by selects or drop zones), `Statements` (a Yes/No grid), `AnswerReveal` (the person works it out, then shows the solution; self-graded in exam mode). Drag and drop works by dragging, by tapping an item and then a target, or with the keyboard (`dragDrop.tapAction`). Text parts use `RichText`.
- Flags and retirement: `FlagActions` opens the flag dialog supplied by the screen (`onFlag`) and `RetireDialog` for maintainers; both send the question's `version`.
- Drafts: the editor works on a flat draft (`areaId` as text, `panelMode`, `answerIndex` for blanks and slots); `draftToSubmission` builds the payload for `POST/PUT`, `questionToDraft` is its inverse, and `draftToQuestion` builds the card shape for the preview.
- Previous version: when the verifier changed a question, `question.previous` holds the earlier version. `PreviousVersion` lists the changed fields (`changedFields`), opens both versions in `QuestionCompareDialog` and, for a person with `can_verify` where the screen passes `onRestored`, offers to restore the earlier one.
- Ordering: `isOrdering` needs slot labels like "Step 1" or "2", no template, no reuse and different answers; otherwise the question is a plain drag and drop.
- New question type: it needs a renderer in `renderers/` and an entry in `RENDERERS`, plus `grading.js` (`expectedAnswers`, `emptyResponse`, `isAnswered`, `gradeQuestion`), `questionTypes.js`, `examMode.maxPoints`/`scoreQuestion` and the editor.
- Similarity: the editor asks the backend for the closest existing questions only when the stem is long enough (`MIN_STEM_LENGTH` 15) and the draft is not inside a new case study. Scores at or above `strong_threshold` are shown as "very likely a duplicate". The reducer ignores answers that arrive for an older draft key.

## Interfaces

- Calls `api.deleteQuestion`, `api.retireQuestion`, `api.restoreQuestion` and through `FlagActions` the flag endpoints supplied by the screen.
- Page images come from `/api/imports/<job>/pages/<n>/`; question pictures from `/api/media/` and `/api/uploads/`.

## Tests

`draftConvert.test.js`, `dragDrop.test.js`, `flags.test.js`, `grading.test.js`, `pagesLabel.test.js` and `similarity.test.js` test the pure logic. `questionVersion.test.js` tests that `api` sends a question's version as `If-Match` (it exercises `shared/lib/api.js`). Run `docker compose exec frontend npm test`.
