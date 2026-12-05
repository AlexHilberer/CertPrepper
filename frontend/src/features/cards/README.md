# Cards feature

The index card study mode: one question at a time, drawn by how well the person knows it.

## Purpose

- Study a scope of an exam (areas, question kinds, tags, difficult mark, memory) card by card; weak cards come back more often.
- Every checked card feeds the shared Leitner box through `report('cards', ...)`, so practice, exam mode and statistics see the same memory.

## Where it fits

A feature folder of the frontend, routed at `/:providerSlug/:examSlug/cards` (`CardsMode`, in `app/App.jsx`). It imports only `shared/` (`api`, `Breadcrumbs`, `Status`, `useFetch`) and `domain/` (`QuestionCard`, and from `domain/study` the filter menu and groups, `leitner`, `questionPool` (`loadNumbers`, `createQuestionPool`), `useStudy`). It imports no other feature.

## Files

| File                | What it does                                                                                                                                                                                                                                  |
| ------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `CardsMode.jsx`     | The page: loads the exam and the study record and moves between setup, running and summary.                                                                                                                                                   |
| `CardSetup.jsx`     | The scope screen: filter menu, the card count of the whole exam (only while no filter is chosen), the not-remembered note, the "No card matches these filters." message and Start. It requests nothing: Start is available at once.                                |
| `CardSession.jsx`   | The running session: draws the next card from the numbers, loads the drawn card and the one after it in one request (`createQuestionPool`), shows a `QuestionCard` (with its number when `show_number_cards` is on), reports and corrects results, End on the left, Skip or Next on the right. |
| `ProgressStrip.jsx` | The compact line of cards seen and good, partly right and wrong counts: the saved card results of the questions in scope plus this session, so it keeps its state between sessions.                                                           |
| `ResultPanel.jsx`   | The result line (outcome and new box) and the correction buttons.                                                                                                                                                                             |
| `SelfRating.jsx`    | "I was right" and "I was wrong" for `answer_reveal` cards, which are not graded automatically; they appear once the person has shown the solution, as in the exam's self check.                                                               |
| `Summary.jsx`       | The end screen: session counts, New/Poor/Medium/Good distribution of the pool (counts and percentages), Study again and Back to the exam page.                                                                                                |
| `cardsStore.js`     | The running session (filter, current card, counts) kept in `sessionStorage` per person and exam, so a trip to the editor or a reload continues where the person was.                                                                          |
| `session.js`        | Pure logic: counters, the saved counts and the strip numbers, result and corrected result with boxes, result line text, correction options, pool distribution.                                                                                |

## How it works

- The setup screen offers the order (random with weak cards more often, or in question order) and mixed answer options; the order is remembered as `random_cards` and the mix as its seed `mix_cards`. The seed only switches mixing on: a card's options are mixed anew every time it is drawn (`mixedCard`, seed plus draw number), so a card that comes back never shows the same order.

- Flag and Edit (for maintainers) are on every card. Editing returns to `cards?resume=1`, which restores the saved session.

- Start asks for the matching question numbers (one request, `loadNumbers`) while the page shows only a spinner, and loads no questions; a scope with no card returns to the scope screen with a message. The session then fetches the drawn card and the next one a card ahead (the card just rated is never drawn next, so drawing ahead changes nothing). The next card comes from `pickNext(numbers, study.boxes, random, last, study.marked)` (a question marked as difficult weighs twice as much), so it never repeats the card just shown unless it is the only one.
- When `QuestionCard` calls `onChecked`, the result is reported at once and the box shown is `boxAfter(previousBox, outcome)`. A correction re-reports with `replace: true` and the box from before the first report, and moves the session count instead of adding one. Checking the same card again after "Try again" counts as a correction.
- `answer_reveal` questions are never graded by `QuestionCard`: the solution stays hidden until the person shows it (`onRevealChange`), then they say whether they were right.
- With remembering turned off the setup says so and results show no box.
- On phones the buttons are full width, at least 44 px high, and the Skip/Next/End row sticks to the bottom; the filter panel opens inline.

## Interfaces

Calls `GET /api/exams/<slug>/`, `GET /api/exams/<slug>/questions/` and, through `useStudy`, the study endpoints (mode `cards`). No events.

## Testing

Vitest next to the files: `session.test.js`. Run `docker compose exec frontend npm test`.
