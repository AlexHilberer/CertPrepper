# domain/study

The pieces every study mode shares: the filter menu that narrows which questions are used, the Leitner box rules, the person's study record and the tag control on a question.

## Purpose

- One scope for practice, exam mode and index cards: areas and question kinds (from the exam) plus the person's tags, difficult mark and memory (how well they know a question).
- One record per person and exam (`useStudy`) with the Leitner box of every question, results per mode, tags and marks.
- The tag and difficult-mark control that a question card shows.

## Where it fits

```mermaid
flowchart LR
  Practice[features/practice] --> Study[domain/study]
  Exam[features/exam] --> Study
  Cards[features/cards] --> Study
  Stats[features/statistics] --> Study
  Study --> API[shared/lib/api.js]
```

Features never import each other, so everything they share about studying lives here (the layer rules are in [`../README.md`](../README.md)).

## Files

| File                  | What it does                                                                                                                                                                                                                                                                     |
| --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `FilterMenu.jsx`      | The checklist popover for the filter groups.                                                                                                                                                                                                                                     |
| `filterGroups.js`     | Builds the groups from the exam detail and the study record (areas, question kinds, My tags, Difficult, How well I know it), drops stale URL values (`knownSelection`), summarises a selection; `FILTER_KEYS` names the URL parameters.                                          |
| `filters.js`          | Selection helpers: an empty selection means "all"; `toggleOption` keeps at least one value.                                                                                                                                                                                      |
| `practiceProgress.js` | `describeProgress`: percent of the practice list checked and the percent of those that are correct.                                                                                                                                                                              |
| `leitner.js`          | The memory groups (New, Poor, Medium, Good), `outcomeOf`, `boxAfter` (as the server moves the box), the box weights and `pickNext` (the weighted draw of the next card) and `pickInOrder` (the next card in question order).                                                     |
| `studyRecord.js`      | Pure helpers over the record: `cleanTag` (a tag as typed, without the spaces around it, as the server stores it), a question's tags and mark, `suggestTags` (the tags to offer for the typed text), `isUnseen` (no box yet), `withTags` and `withResult` (the record as the server will have it, for instant screens). |
| `loadQuestions.js`    | `loadAllQuestions`: every question of an exam that matches the filters, the first page, then the others at the same time, for screens that work on the whole set (statistics).                                                                                                   |
| `questionPool.js`     | `loadNumbers`: the numbers of every match from one request without question text; `createQuestionPool`: loads questions by number a few at a time (`only=`), keeps them and shares requests in flight, for index cards.                                                          |
| `usePrimeOverview.js` | Asks for an exam page's reads in one request (`api.examOverview`); call it before the hooks that read.                                                                                                                                                                           |
| `useStudy.js`         | Loads the record and offers `setTags`, `report` (a checked result), `setHidden` (hide a question for the person only), `renameTag`, `deleteTag` and `forQuestion` (what a card needs). An unloadable record counts as empty.                                                     |
| `scope.js`            | `practiceScope`: what the question calls ask for from the verified-only and own-unverified settings (every question, the verified ones, or those plus the person's own unverified ones). |
| `StudyOptions.jsx`    | The switches of a study mode's order and answer mixing (practice: random order, mix, question number; index cards: own unverified, random order with weak cards more often, mix, question number; exam: own unverified, mix, question number), saved to the account (a shuffle as its seed) so they stay as left and come back the same; on index cards the mix is renewed on every draw of a card.    |
| `studyHelp.js`        | The help texts of the study switches (question number, own unverified questions, solutions at once), shared by `StudyOptions` and the practice settings. |
| `TagInput.jsx`        | The field of the tag popup: the exam's tags that are not on the question are offered while typing (`suggestTags`), ArrowUp/ArrowDown move the highlight, Enter adds it or the typed text, Escape closes the list. |
| `NoteControl.jsx`     | The Notes button of an answered question ("Add note", or "My note" when one exists); opens `NotesDialog`. |
| `NotesDialog.jsx`     | The private note of one question: rendered Markdown in view mode, `MarkdownField` (Write and Preview tabs, no pictures) in edit mode, saved as the person types and on close; a bottom sheet on a phone. |
| `TagControl.jsx`      | The difficult star and a Tags button that opens a popup with the question's tags (a field to add one, a button to remove each); the tags are not shown on the card; `canTag={false}` shows only the star (exam mode hides everything else while the exam runs).                  |

## How it works

- A filter value of one group means "any of these"; groups combine with "and". An empty list is "all". The values are sent to the API as `tag`, `marked` (`1` marked, `0` not marked), `memory` (`new`, `poor`, `medium`, `good`) next to `area`, `context` and `type` (the question type: multiple choice, dropdown, drag and drop, Yes / No, custom).
- Memory is the Leitner box: right moves a question up one box (1 to 5), partly right stays, wrong goes back to box 1; a never-answered question is New (box 0). Poor is boxes 1 and 2, Medium 3, Good 4 and 5. Every mode feeds the same box.
- `useStudy` changes the screen first and corrects it when the server answers or fails (one error banner each).

## Interfaces

`filterGroups(exam, study)`, `knownSelection`, `summarize`, `pickNext(numbers, boxes, random, last, marked)`, `outcomeOf`, `boxAfter`, `useStudy(examSlug)`, `<TagControl study canTag />`, `<NoteControl note number />`, `<FilterMenu groups selected onChange />`.

## Testing

Vitest next to the files: `filters.test.js`, `filterGroups.test.js`, `leitner.test.js`, `studyRecord.test.js`, `loadQuestions.test.js`, `questionPool.test.js`.
