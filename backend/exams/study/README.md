# Study

The server side of practising an exam: composing a timed exam, storing a person's progress and the history of their exam attempts.

## Purpose

The area builds an exam from the verified questions, stores per user and exam which questions were answered, how well and which answer was picked, and keeps the finished exam attempts. The practice screens and the exam mode of the frontend are built on these endpoints. Grading happens in the browser, because the answers are part of the question the API returns.

## Where it fits

It is on the fifth level of [`exams/`](../README.md), above `questions` and `catalog`. It imports `core`, `store`, `accounts`, `catalog` and `questions`, and nothing from the layers beside or above it. `urls.py` imports it, and `assistants/mcp_data/service.py` reuses `service.is_tracking` to decide whether progress may be written.

## Files

| File | What it does |
|------|--------------|
| `service.py` | `is_tracking(user, mode)`: whether the user keeps the results of a study mode (`track_practice`, `track_exam` or `track_cards`). |
| `urls.py` | Routes of progress, answers, study, exam start, attempts and the overview. |
| `overview.py` | `ExamOverviewView`: the exam, practice progress, study record and attempts in one response, built from the same payload functions as the single endpoints (`exam_payload`, `progress_payload`, `study_payload`, `attempts_payload`) with the questions scanned once. |
| `practice/` | Practice mode: `views.py` has progress (GET, PUT, DELETE) and the stored answers. |
| `exam/` | Exam mode: `exam_mode.py` has `build_exam` (picks the questions of an exam), the area allocation, `is_passed` and the constants `PASS_PERCENT` and `DEFAULT_COUNT`; `views.py` has exam start and attempts (list, create, delete one or all). |
| `record/` | The record all modes share: `memory.py` (outcome of a result, Leitner box rules, per-mode counts, tags and the difficult mark, deleting results, the payload), `recording.py` (validates checked results and stores them) `notes.py` (the private notes endpoints) and `views.py` (the study endpoints: record, results, tags, tag rename, delete one question's results). |

## How it works

**Building an exam** (`exam/exam_mode.build_exam(rows, count, weights)`) works on the light question rows of the exam; retired questions are already hidden by `questions.scan`.

```mermaid
flowchart LR
    Rows["verified questions"] --> Case["one case study, up to 5 questions, first"]
    Rows --> Middle["random questions without a panel, spread over the areas, shuffled"]
    Rows --> Scenario["one scenario, all its questions, last"]
    Case --> Exam["exam"]
    Middle --> Exam
    Scenario --> Exam
```

1. Only verified questions are candidates; `count` is capped at their number.
2. One random case study goes first, with up to 5 of its questions (fewer if `count` is smaller), in number order.
3. One random scenario goes last with all its questions, but only a scenario that fits into the remaining count.
4. The middle is random questions that belong to no panel, spread over the areas: equally, or by the user's `weights` (largest-remainder allocation, never above an area's supply; an area that runs out hands its share on). If the middle is still short, other questions fill it.
5. The middle is shuffled. The response carries the questions, the group sizes `{case_study, scenario}` and `pass_percent`.

**Scoring and time** are decided by the client. Every solution is one point (a dropdown blank, a drag and drop target, a statement, a correct choice; a reveal question is worth 1 by self-grading); a choice earns a point per correct tick and loses one per wrong tick, never below 0; blank questions count 0. The default time is 1.5 minutes per question. The server only judges "passed" for an attempt: `points * 100 >= 70 * max_points` (`pass_percent`).

**Progress** is stored per user and exam: for every question the pair `(correct, possible)`, the number of the last question answered, and optionally the picked answer (`response`, a JSON object or list of at most `[progress] max_response_chars` = 2000 characters; all answers of an exam together at most 200,000, beyond which only the result is kept).

- `PUT` writes nothing when the user's `track_practice` preference is off, and still answers 204; the client reads `enabled` from the GET (`tracking` per mode in `GET study/`).
- `GET .../progress/` returns `{enabled, total, answered, correct, last_number, resume_page}`. `resume_page` is the page holding the first unanswered question, for a given `size`; with `seed` the questions are counted in that random order (the order the runner shows). Only questions that are currently visible (not retired, not deleted) count, so the numbers move when a question is retired.
- `GET .../progress/answers/` returns the stored answers (empty when tracking is off) so the runner shows checked answers again.
- **Study record.** One row per person and exam (`study` table) holds, for every question, a Leitner box (0 never answered, 1 to 5) and counts of good, partial and wrong answers per mode (`practice`, `exam`, `cards`), plus the person's tags and difficult marks. Every mode feeds the same box: right moves up one box, partly right stays, wrong goes back to box 1. A result is good when `correct == total`, wrong when `correct == 0`, else partial. Memory groups: New (0), Poor (1 to 2), Medium (3), Good (4 to 5).
- Practice results arrive through `PUT .../progress/`, exam results through the optional `results` of `POST .../attempts/`, card results through `POST .../study/results/`. Nothing is recorded for a mode while its switch (`track_practice`, `track_exam` or `track_cards`) is off; tags and marks are always stored.
- Tags are per person and exam and stored exactly as typed, only without the spaces around them (`VNet` and `vnet` are two tags), at most `[study]` `max_tags_per_exam`, `max_tags_per_question` and `max_tag_length`. Renaming into an existing tag merges the two.
- Purging a question or deleting a user removes their progress and attempts (see [`questions`](../questions/README.md) and [`accounts`](../accounts/README.md)).

**Attempts** are finished exams: `{points, max_points, questions, time_limit, time_used, finished_by}` with `finished_by` either `submitted` or `time_up`. They are stored only when tracking is on; the list is newest first.

## Interfaces

All under `/api/`, signed in:

- `GET`, `PUT`, `DELETE exams/<slug>/progress/` (PUT body `{number, total, correct, response?}`; a `response` of `null` forgets the stored answer)
- `GET exams/<slug>/progress/answers/`
- `GET exams/<slug>/overview/` (`?parts=` limits the parts, comma separated; `?size=`, `?verified_only=1` for the progress, `?exam_verified_only=1` for the exam counts; `own_unverified=1` and `exam_own_unverified=1` add the unverified questions the person created): `{exam, progress, study, attempts}`, each equal to the single endpoint's answer
- `POST exams/<slug>/exam/` `{count?, weights?, own_unverified?, boost?}` (`weights` is `{area id or "none": number 0..1000}`, at least one above 0; `count` from 1 to the verified total, or the verified total plus the unverified questions the person created with `own_unverified: true`, default `min(60, available)`; `boost` is `{weak?, marked?}`, whole numbers 1 to `max_boost`, how much likelier poorly known (box 1-2) and difficult-marked questions are in the middle part of the exam)
- `GET`, `DELETE exams/<slug>/study/` (`?mode=` limits the delete to one mode): `{tracking, boxes, marked, tags, stats, totals}` (`tracking` says per mode whether results are kept)
- `POST exams/<slug>/study/results/` `{mode, results: [{number, correct, total, replace?}]}` (`replace` corrects the last result of that question)
- `DELETE exams/<slug>/study/marks/?mode=` removes the difficult mark from every question, or only from the questions that have results in that mode
- `GET exams/<slug>/study/notes/` lists the numbers the person wrote a note on; `GET`/`PUT exams/<slug>/study/notes/<number>/` read and save the person's private Markdown note on one question (`{text}`, at most `max_note_chars`; an empty text removes it). Notes sit in their own `notes` table, so they never load with the study record.
- `PUT exams/<slug>/study/hidden/` `{number, hidden}` hides a question for the person only (stored in the record as `hidden`, not tied to the `track_*` preferences); the record lists only hidden questions that still exist (a deleted one stays stored, so restoring it brings the hiding back); hidden questions leave the question list (unless `include_hidden=1`), exam start, practice progress and the voice assistant
- `PUT exams/<slug>/study/tags/` `{number, tags, marked?}`, `DELETE exams/<slug>/study/tags/?name=`, `POST exams/<slug>/study/tags/rename/` `{from, to}`
- `DELETE exams/<slug>/study/<number>/` (`?mode=` for one mode)
- `GET`, `POST`, `DELETE exams/<slug>/attempts/` (`POST` also takes `results: [{number, correct, total}]`) and `DELETE exams/<slug>/attempts/<id>/`

Settings in [`../../config/system.toml`](../../config/README.md): `[exam_mode] pass_percent, default_count, max_weight, max_boost` and `[progress] max_response_chars, max_responses_chars`, each overridable with `CERTPREPPER_<SECTION>_<KEY>`. Tables: `progress` and `attempts` (in `store`).

## Tests

`../tests/study/` covers exam composition, progress and attempts.

```bash
docker compose exec backend python manage.py test exams.tests.study --parallel 4
```
