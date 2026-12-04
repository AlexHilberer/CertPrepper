# Exam mode feature

A timed mock exam for one exam, scored in the browser, with a stored session that survives a reload.

## Purpose

A timed mock exam for one exam: the person chooses how many questions and how much time, answers without feedback, may leave a scenario only once, and gets a score, a self-check for reveal questions and a result with the review of every question. Finished attempts are stored in the exam history.

## Where it fits

A feature folder of the frontend. It imports only `shared/` (`api`, `auth`, `Breadcrumbs`, `Status`, `ConfirmDialog`, `ErrorNote`, `RichText`, `Icon`, `useAction`, `useFetch`, `format`, `analytics`) and `domain/` (`examMode`, `examSession`, `grading`, `questionTypes`, `QuestionCard`, `ContextPanel`, question `renderers`). It imports no other feature. It is routed at `/:providerSlug/:examSlug/exam` (`ExamMode`, in `app/App.jsx`), reached from the exam landing page of the catalog feature, which also lists the attempts this feature saves.

## Files

| File                  | What it does                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ExamMode.jsx`        | Page that picks the phase screen: setup (with the exam history below it), running or overview, self-check, result.                                                                                                                                                                                                                                                                                                                                       |
| `useExamSession.js`   | Hook that holds the session: `localStorage` persistence, one-second timer against a stored deadline, saving the attempt at the end.                                                                                                                                                                                                                                                                                                                      |
| `examFlow.js`         | Pure session transitions: start, answer, go to a question, overview, finish, scenario acknowledgement, `answeredCount`, `unansweredCount` and `answerStates` (one state per question for the overview and the question buttons).                                                                                                                                                                                                                         |
| `ExamSetup.jsx`       | Setup form: question count, minutes, optional weights per area (remembered per exam in the preference `exam_weights`, saved when an input loses focus, with a reset button), a choice to favour poorly known and difficult-marked questions, the switch for the person's own unverified questions and the answer-mixing switch (remembered as the seed `mix_exam`, so the mix is the same each time until mixed again); starts the exam through the API. |
| `ExamRunning.jsx`     | The running screen: clock, question, navigation, finish confirmation, and Abandon or the close button (X), which both ask first because leaving forfeits the exam.                                                                                                                                                                                                                                                                                       |
| `ExamQuestion.jsx`    | One question with its case study or scenario panel, the answer renderer for its type and the question number when switched on, a "Not seen" badge when the person has never answered the question in any mode, and the difficult star (no tags and no other hints while the exam runs).                                                                                                                                                                  |
| `QuestionNav.jsx`     | The row of numbered buttons with answered and locked state.                                                                                                                                                                                                                                                                                                                                                                                              |
| `Overview.jsx`        | The overview grid of all questions before finishing.                                                                                                                                                                                                                                                                                                                                                                                                     |
| `ScenarioWarning.jsx` | The warning shown before the scenario group, with "Not yet, go back".                                                                                                                                                                                                                                                                                                                                                                                    |
| `SelfCheck.jsx`       | After the exam: the person marks each reveal question as right or wrong.                                                                                                                                                                                                                                                                                                                                                                                 |
| `ExamResult.jsx`      | Verdict, score, time, retry saving the attempt, and every question with its solution.                                                                                                                                                                                                                                                                                                                                                                    |

## How it works

```mermaid
flowchart LR
  setup[ExamSetup] -->|POST exam| running[ExamRunning]
  running <--> overview[Overview]
  running -->|finish or time up| check{reveal questions?}
  check -->|yes| self[SelfCheck]
  check -->|no| result[ExamResult]
  self --> result
  result -->|POST attempt| history[(attempt history)]
```

- `POST /api/exams/<slug>/exam/` returns the composed exam (from verified, non-retired questions: a case study first, a scenario last, the middle random or by area weights). The browser keeps the whole session, including the questions with their answers, in `localStorage` (key `certprepper.exam.<user id>.<exam slug>`), so a reload resumes it. The clock is a stored deadline, not a counter.
- Default size is `min(60, verified questions)`, default time 1.5 minutes per question (`domain/exam/examMode.js`). The pass mark comes from the start response (`pass_percent`, set by the server, 70 by default).
- Grading is client-side because the API response carries the answers; the stored session therefore holds them too. `restoreSession` fills fields a stored session lacks.
- Scoring: one point per solution; a multiple choice earns a point per correct tick and loses one per wrong tick, never below zero; blank questions score 0; reveal questions are worth 1 by self-grading.
- Scenario lock: entering the scenario group shows `ScenarioWarning`; after confirming, a scenario question that is left is locked, and scenario questions open strictly in order (`reachableIndexes`, `lockAfterLeaving`). Ordinary questions stay reachable until the end.
- When time runs out the session finishes with reason `time_up`. The attempt is saved (`POST /api/exams/<slug>/attempts/`) only when the `track_exam` preference is on; the stored session stays until the save succeeded, so "Retry saving" works after a reload.

## Interfaces

Calls `GET /api/exams/<slug>/?verified_only=1`, `POST /api/exams/<slug>/exam/` `{count, weights?}` and `POST /api/exams/<slug>/attempts/`. Browser storage holds the unfinished session. Analytics event `exam_started`.

## Tests

`examFlow.test.js` next to the file covers the transitions; the scoring and locking rules are tested in `frontend/src/domain/exam/examMode.test.js` and `examSession.test.js`. Run `docker compose exec frontend npm test`. UI check: `frontend/uicheck/run.sh mobile` visits the exam setup at phone width.
