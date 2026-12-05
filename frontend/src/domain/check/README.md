# check

The question check (verifier) pieces that more than one screen uses: the Check action of a question, its verdict and the polling around a run.

## Purpose

A check compares a question with the provider's documentation and returns a verdict. This folder holds the Check action of one question with its verdict, the verdict display, the stop rules for polling while a check runs, and the helpers behind them.

## Where it fits

Part of `domain/`: it imports `shared/` only. It is used by the editor (the check of the question being edited) and by the review tabs (Questions and Checks). Styles: `styles/features/review.css`.

## Files

| File                | What it does                                                                                                                                                                           |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `QuestionCheck.jsx` | The Check action of one question (admins only) and its verdict (maintainers see it); its `children` are more buttons for the bar beside Check (Verify, Set to unverified); renders nothing when the provider has no documentation source and no children.                                    |
| `CheckResult.jsx`   | A verdict chip with a collapsible explanation, proposed answer and sources; shows a hint when the question changed since the check.                                                    |
| `checks.js`         | Verdict labels and chip tones, summary rows, text previews (`excerpt`, HTML stripped), safe source links, the poll intervals and the stop rules (`startRun`, `nextRun`, `isNewCheck`). |

## How it works

- Verdicts: Still correct, Outdated, Answer differs, Ambiguous, Inconclusive and Check failed. Only http and https source links are shown.
- Checks are queued with `POST /api/questions/<id>/check/` and made asynchronously. `QuestionCheck` polls `GET /api/questions/<id>/check/` every 5 seconds, at most 24 times, until a check with a newer `checked_at` appears.
- A run over several questions (started from the review tab) is tracked by `checked_since`, the number of checks newer than the moment the run was queued. `nextRun` finishes the run when that number reaches the queued count, and marks it stalled after 6 polls without change. The review tab polls every 10 seconds (`EXAM_POLL_MS`). Counting newer checks lets a re-check of a question that already had one finish.

## Interfaces

`GET` and `POST /api/questions/<id>/check/`, `GET /api/checks/selected/` (progress of a run).

## Tests

`checks.test.js` covers the helpers and the stop rules. Run `docker compose exec frontend npm test`.
