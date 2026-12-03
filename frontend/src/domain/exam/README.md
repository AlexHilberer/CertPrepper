# exam

Exam-level building blocks shared by several screens: scoring, the exam clock, the stored session, PDF export, areas and exam dialogs.

## Purpose

The pieces that more than one screen needs about an exam: scoring and the clock of exam mode, the exam in progress kept in the browser, the PDF export dialog, the area editor and its panel, the exam picker, and the dialogs that create a provider or an exam or ask for a typed confirmation before a deletion.

## Where it fits

Part of `domain/`: it imports `shared/` and `domain/question` (`examMode.js` reuses the grading of `question/grading.js`). Used by catalog and the exam feature (`examMode.js`, `examSession.js`, `ExportDialog`), admin and review (`AreaEditor`), and admin and catalog (the new-exam, new-provider and delete dialogs, `exportOptions.js`). Styles: `styles/domain/exam.css`.

## Files

| File                      | What it does                                                                                                                                                                                                                                                                       |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `useAttempts.js`          | The person's recorded attempts of one exam (`useFetch`), shared by the Exam tile and the history so they are read once.                                                                                                                                                            |
| `attemptStats.js`         | `averagePercent`: the rounded mean percentage over all recorded exams, null without any.                                                                                                                                                                                           |
| `AttemptHistory.jsx`      | The person's exam attempts (passed in from `useAttempts`) as a fold-out (count and, unless `showLast` is off, the last result in its heading) with delete one and delete all; shut inside the Exam tile of the exam page, an open panel of its own on the start page of exam mode. |
| `AreaEditor.jsx`          | Edits the areas of one exam (rename, add, reorder, remove) and saves them in one call; reports unsaved changes through `onDirtyChange`.                                                                                                                                            |
| `AreasPanel.jsx`          | Exam picker plus `AreaEditor` with a discard-changes dialog when switching exams; used by Exam maintenance and Admin, only `canRemove` follows the role (admins).                                                                                                                  |
| `ExamPicker.jsx`          | A single-select `SearchSelect` of exams (code, title, provider searchable); `emptyLabel` is the clearing row, optional per-exam `counts`.                                                                                                                                          |
| `ExamScopedTab.jsx`       | The picker with loading, error and empty states for the exams a person maintains (`useMaintainedExams`); children show once an exam is chosen.                                                                                                                                     |
| `ConfirmDeleteDialog.jsx` | Asks an admin to type a confirmation text before running `onConfirm`; shows a warning and the error of a failed deletion (`useAction` + `DialogFooter`).                                                                                                                           |
| `ExportDialog.jsx`        | Choose the content and placement of an exam PDF; shows the matching pre-built file, its state and a download link, and lets the allowed person queue a build.                                                                                                                      |
| `PinButton.jsx`           | Pins or unpins an exam for the signed-in person (stored in the preference `pinned_exams`); a text button or, with `isIconOnly`, an icon button.                                                                                                                                    |
| `NewExamDialog.jsx`       | Form for a new exam of a provider (code, title, areas and so on); field errors from the server (`useAction().fields`) are shown next to the fields.                                                                                                                                |
| `NewProviderDialog.jsx`   | Form for a new provider (`useAction` + `DialogFooter`).                                                                                                                                                                                                                            |
| `areaDraft.js`            | Pure helpers of the area editor: rows from the saved areas, adding a row, the request body, change detection, the first problem with the names, and how many questions would be left without an area.                                                                              |
| `examMode.js`             | Exam mode rules: defaults, points per question, pass check, scoring an exam by group, remaining seconds and the clock text.                                                                                                                                                        |
| `examSession.js`          | Load, save and clear the exam in progress in `localStorage` (through `safeStorage`), per user and exam.                                                                                                                                                                            |
| `exportOptions.js`        | Single source of PDF labels and helpers: state labels and chip colours, content labels, placement notes, state counts and summary, `isBuilding`, the unverified modes (`UNVERIFIED_MODES`, `unverifiedQuery`, `isBuiltOnRequest`), and finding the pre-built variant that matches the chosen options.                                                                |
| `StateChip.jsx`           | The chip of a PDF state (with an optional count); used by `ExportDialog` and the admin list.                                                                                                                                                                                       |
| `VariantTable.jsx`        | The variants of one exam with state, failure reason and build date; a build button per row only when `onBuild` is given (admin).                                                                                                                                                   |
| `useBuildPolling.js`      | Reloads a PDF list every few seconds (`usePollWhile`, `QUESTION_POLL_MS` by default) while any variant is building.                                                                                                                                                                |

## How it works

- Scoring (`examMode.js`): every solution is one point: a dropdown blank, a drag and drop slot, a statement, a correct choice; an answer-reveal question is worth 1 by self-grading. A multiple-choice question earns a point per correct tick and loses one per wrong tick, never below 0. Case study and scenario questions form groups of their own next to the exam's areas, scenarios last. `scorePercent` rounds down, so a shown percentage never reaches the pass mark unless the exam passes; `isPassed` compares exact points with a pass percentage given by the caller. The default size is `DEFAULT_QUESTIONS` (60) and the default time is 1.5 minutes per question.
- Clock: the exam stores a deadline, not a counter, so a reload continues with the right time (`remainingSeconds`, `formatClock`).
- Session: the whole exam (questions, phase, responses, deadline, lock state) is saved under the key `certprepper.exam.<userId>.<examSlug>`; `loadSession` rejects data without questions or a phase. Storage failures are logged with `console.warn` and never thrown.
- PDF export: the backend pre-builds the variants an exam offers (content: questions only, with solutions, with solutions and explanations; case studies and scenarios in an appendix or with each question; only for the kinds the exam has). `ExportDialog` loads the list (`api.exportList`), picks the variant with `findVariant`, shows its state (up to date, outdated, building, not built yet, failed) and links to the file. Variants with unverified questions (the "Unverified questions" choice: none, only mine or all) are not built ahead of time; the dialog's Export button queues a fresh build every time through `api.buildExport` (`onRequestAction` picks the buttons: wait, download, export again, or download the earlier build when it is outdated); such PDFs stay for 30 days, and a person's own PDF of an exam is replaced by their next export of that exam. The other builds are for admins. The admin PDFs tab (`features/admin/ExportsManager`) shows the same variants for all exams through `VariantTable`, `StateChip` and `useBuildPolling`; only the actions differ by role.
- Practice grading (`question/grading.js`) and exam scoring (`examMode.js`) differ by design: practice marks a multiple-choice answer right only if it is exact, exam mode gives partial points.
- Areas: `AreaEditor` is mounted with `key={exam}` so rows never carry over to another exam. Removing an area is only offered when `canRemove` is true (admins); the dialog warns how many questions end up without an area.

## Interfaces

Calls `api.examAreas`, `api.saveAreas`, `api.exportList`, `api.buildExport`, `api.createExam` and `api.createProvider`. The stored exam session uses the `localStorage` key above.

## Tests

`areaDraft.test.js`, `examMode.test.js`, `examSession.test.js` and `exportOptions.test.js` (helpers). Run `docker compose exec frontend npm test`.
