# Statistics feature

The study statistics page of an exam: results per mode, how well the questions are known, a table of questions and the person's tags.

## Purpose

- Shows what the person's study record says: good, partial and wrong answers per mode (practice, exam, index cards), the memory distribution (New, Poor, Medium, Good) and every question with a trace, weakest first.
- Deletes results (one mode, one question or everything, always confirmed) and renames, merges and deletes tags.

## Where it fits

A feature folder of the frontend. It imports only `shared/` (`api`, `useFetch`, `Breadcrumbs`, `ConfirmDialog`, `PageTitle`, `Pagination`, `Status`) and `domain/study` (`useStudy`, `loadAllQuestions`, the Leitner groups). It imports no other feature. It is routed at `/:providerSlug/:examSlug/statistics` (`Statistics`, in `app/App.jsx`).

## Files

| File                   | What it does                                                                                                                                                                                                                                                                                                                       |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Statistics.jsx`       | The page (View buttons of all lists open one `QuestionPreviewDialog`): loads the exam, the progress and the study record, and the questions only when the table, the hidden list or a tag is opened; hosts the one confirm dialog for every delete.                                                                                                                                             |
| `ModeTiles.jsx`        | One tile per mode: counts, share good, a stacked bar with text values and a confirmed Delete.                                                                                                                                                                                                                                      |
| `PracticeProgress.jsx` | How far the person is through the practice list (checked, correct) with a confirmed Reset progress.                                                                                                                                                                                                                                |
| `ExamHistory.jsx`      | The recorded exams (`domain/exam/AttemptHistory`) with delete one or all.                                                                                                                                                                                                                                                          |
| `MarkManager.jsx`      | Removes the difficult marks: all, or only on questions answered in one mode (`marksIn` counts them).                                                                                                                                                                                                                               |
| `Disclosure.jsx`       | A panel that shows only its heading (with a count) until opened; `onOpen` runs on the first opening, so the questions load then.                                                                                                                                                                                                   |
| `SectionTitle.jsx`     | A panel heading with an icon.                                                                                                                                                                                                                                                                                                      |
| `HiddenQuestions.jsx`  | The questions the person hid for themselves, each with View question and Restore.                                                                                                                                                                                                                                                  |
| `KnowledgeBoxes.jsx`   | The New, Poor, Medium and Good counts (the total comes from the progress), with a "?" that explains the five boxes.                                                                                                                                                                                                                |
| `QuestionTable.jsx`    | The question table with three groups of toggle chips (Difficult: Marked as difficult; How well I know it: Poor, Medium, Good; My tags), each with the number of matching questions: any chosen chip of a group counts, the groups combine with "and", and with nothing chosen every question is listed; paging, per-row View (opens the question in a preview dialog, so the filters stay) and Delete all and a bordered x beside each mode's count (inline, so it never covers the numbers) that deletes only that mode's results of the question, and Delete all; rows become stacked cards on phones. |
| `TagManager.jsx`       | Every tag (click it to list its questions) with its question count, inline Rename (merges into an existing tag) and a confirmed Delete.                                                                                                                                                                                            |
| `TagQuestions.jsx`     | The questions that carry one tag, each with the tag control (add, change, remove tags) a View question button (preview dialog) and an Edit link for maintainers; opened by clicking a tag in the tag manager (`?tag=` in the URL).                                                                                                                    |
| `summary.js`           | Pure logic: the modes, percent good, the tile data and the box distribution.                                                                                                                                                                                                                                                       |
| `FilterChips.jsx`      | A labelled row of toggle chips with counts, used by the question table. |
| `rows.js`              | Pure logic: markdown-free stem preview, row building, weakest-first sort, filters and paging.                                                                                                                                                                                                                                      |
| `tagList.js`           | Pure logic: tags with their question counts.                                                                                                                                                                                                                                                                                       |

Styles: [`../../styles/features/statistics.css`](../../styles/features/statistics.css).

## How it works

- The table lists only questions with a trace (results, a box, a tag or a difficult mark), sorted by most wrong answers over all modes, then most partial, then the lowest Leitner box. Filters: All, Poor, Good, Marked difficult (client-side) and a tag name text; 25 rows per page.
- All questions are loaded (unverified too, since practice can use them); New is the question count minus the questions that have a box.
- Deleting results calls `api.deleteStudyResults` with `{mode}`, `{number}` or nothing and then reloads the record. Deleting every mode of a question also resets its box (done by the server).
- When a mode is not remembered (`study.tracking`) a note names it and says new results are not recorded; existing records stay visible and deletable.
- Below 640 px the tiles stack, the table rows reflow into cards (mode counts in a row) and buttons are at least 44 px high.

## Interfaces

Uses `useStudy(examSlug)`, `api.exam`, `api.deleteStudyResults(examSlug, {number, mode})` and `loadAllQuestions`. No analytics events.

## Testing

Vitest next to the files: `summary.test.js`, `rows.test.js`. Run `docker compose exec frontend npm test`.
