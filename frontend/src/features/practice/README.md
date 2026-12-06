# Practice feature

The question runner, the main study screen: a paged, filterable list of an exam's questions that the person answers one by one.

## Purpose

The runner: a paged list of an exam's questions that the person answers and checks one by one, with filters, two independent shuffles, remembered answers, and flagging a faulty question. This is the main study screen.

## Where it fits

A feature folder of the frontend. It imports only `shared/` (`api`, `Breadcrumbs`, `Pagination`, `Status`, `Dialog`, `Switch`, `HelpTip`, `Icon`, `usePopover`, `useFetch`, `useIsStale`, `Notice`, `useClampedPage`, `optimistic`, `analytics`, `auth`) and `domain/` (`QuestionCard`, `ExportDialog`, `questionTypes`, `flags`). It imports no other feature. It is routed at `/:providerSlug/:examSlug/questions` (`ExamRunner`, in `app/App.jsx`); the catalog landing page links to it and the editor's links lead back to it. `QuestionCard` links each card to `/<provider>/<exam>/questions/<id>/edit` (the editor feature).

## Files

| File                  | What it does                                                                                                                                                                |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `BackToExam.jsx`      | A button at the bottom right, shown after scrolling, that goes back to the exam page.                                                                                       |
| `ExamRunner.jsx`      | The page: loads the exam and one page of questions, restores saved answers, renders a `QuestionCard` per question, pagination, export and flag dialogs; with `?question=<n>` it shows that question alone.                     |
| `useRunnerParams.js`  | Reads page, size, filters, `retired`, `random` and `mix` from the URL (validated) and returns `goTo` to change them.                                                        |
| `preferences.js`      | Pure logic: URL parameters against saved preferences (`runnerSettings`, `runnerQuery`), seed and focus parsing (one digit rule) and seed creation, count of active options. |
| `PracticeOptions.jsx` | The "Practice settings" popover (bottom sheet on phones): which questions, order and answers, each setting with a help tip, including the question number switch (the two shuffles share `ShuffleSetting`).       |

## How it works

```mermaid
flowchart LR
  url["URL: page, size, area, context, retired, random, mix"] --> params[useRunnerParams]
  prefs["preferences: page_size, verified_only, own_unverified_practice"] --> params
  params --> load["GET exam questions (seed from random)"]
  load --> mix["shuffleQuestion (seed from mix)"]
  mix --> cards[QuestionCard per question]
  cards -->|"onChecked"| save["PUT progress"]
```

- The URL is the state: `page`, `size`, repeated `area`, `context`, `tag`, `marked` and `memory` (the filters are built by [`domain/study`](../../domain/study/README.md)), `verified` (only verified questions), `own` (own unverified questions in, while verified-only is on), `retired` (`hide`, `show`, `only`), `random` and `mix`. Values equal to the saved preferences (`page_size`, `verified_only`, `own_unverified_practice`) are left out. Filters not offered by the exam are removed from the URL.
- Random order and mixed options are remembered per person as their seeds (`random_practice`, `mix_practice`; empty when off): switching one on or "again" saves the new seed, and returning to practice without a seed in the address uses the saved ones, so the same order and mix come back. Two shuffles are independent. `random=<seed>` is sent to the API as `?seed=` and orders the filtered questions on the server. `mix=<seed>` mixes answer options in the browser (`shuffleQuestion`) for multiple choice, dropdown options (and the order of the dropdowns when the question has no text template; code dropdowns stay as authored), drag and drop items and statements rows; a multiple choice with "all of the above" style options stays unshuffled. "Shuffle again" and "Mix again" create a new seed.
- Continue: `?focus=<number>` (from the landing page's Continue) scrolls that card into view once the page is loaded, outlines it briefly and is then removed from the URL with a replace; `runnerQuery` writes it only when a caller passes it (the mount effect that adds the saved seeds does), so the person's own page changes drop it.
- Single question: `?question=<number>` (from the statistics page's View links) shows that one question alone, whether hidden or not, with a "Show all questions" button that removes it; `runnerQuery` keeps it through setting changes.
- Remembered answers: when the preference `track_practice` is on, `GET .../progress/answers/` provides stored answers and `QuestionCard.onChecked` calls `saveProgress`; a failed save shows one error banner (`progress-not-saved`). Answers are always stored in the original option order (`toStoredResponse`) and shown in the mixed order (`fromStoredResponse`); a card is keyed by question and mix seed, so it remounts with the answer in the new order. A mixed question is graded against the original answers: `shuffleChoices` relabels the answers together with the choices and `mixMap` converts a stored response back.
- A new query (filter, page, size, shuffle) hides the old page at once and shows the `Status` spinner until the new page arrives (`useIsStale`); a reload of the same query (after deleting a question) keeps the list in place.
- Solutions are shown at once when the `reveal_solutions` preference is on; the popover switch changes it for the page only.
- Deleting a question from its card hides it immediately and restores it if the call fails (`optimistic`).
- The exam's retired questions are hidden by default; the Retired select appears only when the exam has some.

## Interfaces

Calls `GET /api/exams/<slug>/` (counts, areas, contexts), `GET /api/exams/<slug>/questions/` (with `page`, `page_size`, `area`, `context`, `verified_only`, `retired`, `seed`), `GET /api/exams/<slug>/progress/answers/` and `PUT /api/exams/<slug>/progress/`, `GET /api/flags/mine/?exam=` and `POST /api/questions/<id>/flags/`. Analytics events: `random_practice_started`, `mixed_practice_started`, `question_flagged`.

## Tests

Vitest tests next to the files: `preferences.test.js`. Run `docker compose exec frontend npm test`. UI checks (`frontend/uicheck/run.sh <name>`, backend with `AUTH_MODE=local`): `runner` (options popover, both shuffles, remembered answers), `mobile_widths` (practice page and its sheet at 320 to 412 px), `mobile`.
