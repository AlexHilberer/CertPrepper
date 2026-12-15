# Questions

Everything about a single question after it exists: listing, submitting, editing, review, flags, the deleted-items bin, panels, source pages and the duplicate search, plus the public question format.

## Purpose

This folder lets learners and maintainers work with questions: list and filter the questions of an exam, submit and edit them, run the maintainers' review (verify, problems, retire, delete), handle flags raised by learners, restore deleted items, manage the case studies and scenarios (panels) a question can belong to, keep the PDF source pages a reviewer needs and show likely duplicates in the editor. The public question format lives in `schema/` ([schema/README.md](schema/README.md)).

## Where it fits

Layer `questions`, above `catalog` and below `practice`, `imports`, `exports`, `admin_api` and `assistants`. It imports from `core`, `store`, `ai`, `accounts` and `catalog`, and nothing above. It is imported by `urls.py` (the route list), `practice`, `imports` (commit, PDF build, JSON formats, matching preview) and `assistants` (question helper, MCP data); the separate `mcp_server` package reaches it through `assistants`.

## Files

| File | What it does |
|------|--------------|
| `urls.py` | The routes of this area (questions, panels, flags, review, trash, badges, similar search). |
| `scope.py` | `normalize_tag` (the stored form of a tag) and `narrow`: keeps the rows with a person's tags, difficult mark or memory group (Leitner box) from their study record; `checked` validates the filter values. Used by the question list (practice and index cards); an exam always draws from all verified questions. |
| `question_views.py` | Question list with filters (`area`, `context`, `type`, `tag`, `marked`, `memory`, `verified_only` (with `own_unverified=1` the person's own unverified questions stay; `owner=<username>` does the same for that name and is honoured only for the PDF workers), `retired`, `q`, `seed`, `include_hidden`; the last three personal ones use the person's study record; `numbers=1` adds the numbers of all matches, `only=3,7` returns just those questions, at most 10), create, read, edit, delete, verify, restore the version before the verifier's change, accept a problem, retire. |
| `lookups.py` | The shared view helpers: `load_question` (404 for missing or deleted, takes `If-Match` as the version), `maintained_question` and `maintained_by_slug` (the permission preambles), `question_view` / `question_response`, `exam_ref`, `cards_of` / `exam_questions` (full questions behind light rows, panels included), `summaries_of` (the light `question_summary` for the browse list), `fetch_rows` (documents: one partition query for more than `FETCH_SIZE` rows, point lookups otherwise), `group_by_exam`, `verified_rows`, panel lookups. |
| `params.py` | `choice`: a query parameter that must be one of a set (400 otherwise). |
| `saving.py` | `commit_question` (save, recount the exam, optionally refresh the embedding) and `settle` (the part after a save): retire, delete and verify skip the embedding, edits and verifier changes refresh it. |
| `serializers.py` | `question_data` and `panel_data`: the JSON shape of a question, with person names and source pages only for those allowed to see them. |
| `question_validation.py` | Per-type validators for submitted questions (and the panel field checks shared with the panel edit); errors keyed by field path, length and count caps. The question text is required except for a prose-template question (one sentence with the dropdowns inside), whose template is the question. |
| `submissions.py` | Saves a validated submission as Unverified (numbering with retry, new panel written first and removed again on failure), updates, verifies. |
| `verification.py` | What the verifier agent is asked and what is stored: `request_text`, `pictures` (the question's exhibit images, at most a few and not huge, sent to the model with the text), `normalize` (a known verdict, a source for anything but ok, at most a few sources), `proposal_of` (the correction the verifier proposes: text, explanation and, for multiple choice, the correct choices by exact text), `apply_proposal` (the question becomes Unverified and keeps its earlier version in `previous`), `restore_previous`, `save_result` and `pending` (questions without a current check). |
| `check_views.py` | The check endpoints (maintainers read, only admins start a check because it costs model time): `GET/POST /api/questions/<id>/check/` (the stored verdict with a `stale` flag, or queue one check) and `GET/POST /api/exams/<slug>/checks/` (`exam_checks` builds the GET body; `checked` (current checks), `pending` (what a run would queue: missing, failed or stale), verdict counts of the current checks, and findings, or queue the unchecked ones up to `limit`). Only exams whose provider has a documentation source can be checked. |
| `check_list_views.py` | `POST/GET /api/checks/selected/`: admins queue the chosen question ids; the GET counts those checked since a moment. |
| `browse.py` | The one row selection behind the question lists: `in_preset` (the rule of each preset on a light row), `scoped_exams` and `request_filters` (the `exam` and `area`/`type`/`verdict` params, shared by the list and the overview), `lean_rows` (one scan with only the columns the presets read, for the overview), `rows_for` (the narrowest table query, then preset, area, type and verdict filters), `preset_counts` (all six counts in one pass), `with_stale` (adds checks that no longer match the question), `sorted_rows` (the order of the lists), `search` (`q` per exam on 8 threads, through `text_filter`), `stored_checks` (one thread per exam). Used by `browse_views.py` and `overview_views.py`. |
| `browse_views.py` | `GET /api/questions/browse/`, the question list for maintainers and admins (see Browse list below). |
| `overview_views.py` | `GET /api/review/overview/`: everything the exam maintenance page shows besides the list, from one scan of the exam rows and one pass over the stored checks (see Review overview below). |
| `problems.py` | The two problem kinds (`no_area`, `reveal_only`), accepted problems, `matches_filter` behind the Problems queue and `problem_filter` (the `problem` and `state` params). |
| `flags.py` | Flag rules: kinds, text and link limits, one open flag per user, kind and question; accepting or denying settles all open flags of the same kind. The kind `sync_conflict` is opened only by the peer sync (`create_sync_conflict`, user `sync`, no conversation) for the version that lost; accepting applies its proposal to the question. |
| `flag_views.py` | Flag endpoints, the review list of open flags and the menu badge counts. |
| `retirement.py` | `set_retired`: hides a question from practice, exam mode, progress and PDFs without deleting it; `set_deleted`: the soft delete and its restore. |
| `panel_views.py` | Case studies and scenarios of an exam: list with their questions, edit title, kind and text. |
| `similar_views.py` | `POST .../questions/similar/`: the closest existing questions to a draft. |
| `source_pages.py` | Copies, links and releases the PDF page images a reviewer sees beside an imported question. |
| `model_shapes.py` | The six strict JSON shapes the model is asked for when converting a question, generated from `schema/check.py`'s `SPEC`, and `shape_problems`, the check that its answer is a valid question. |
| `trash.py` | The deleted-items bin (the list shows the newest 200 deleted questions and `questions_total`): list, restore and purge (with cascades) of questions, exams and providers. |
| `trash_views.py` | The admin-only endpoints over `trash.py`. |

The public question format lives in [schema/](schema/README.md), which has its own README.

## How it works

Question ids are `<exam-slug>.<number>`; numbers are never reused (a deleted question keeps its number, so an import rerun cannot clash with it). The stored question uses the internal types `multiple_choice`, `dropdown`, `drag_drop`, `statements` and `answer_reveal` with a `payload` that always has every key (`full_payload`). The API serves `{id, version, number, type, status, area, stem, explanation, answer_text, retired, payload, flags, panel, ...}`.

```mermaid
stateDiagram-v2
    [*] --> Unverified: submit or import commit
    Unverified --> Verified: maintainer verifies
    Unverified --> Unverified: creator edits
    Unverified --> Verified: maintainer edits
    Verified --> Verified: maintainer edits
    Verified --> Unverified: maintainer sets it back
    Verified --> Unverified: verifier applies a proposal
    Unverified --> Verified: restore previous (old status)
```

Retired and deleted are marks on the row (`retired`, `deleted_at`), not statuses, so the status survives them: retiring hides the question from practice, and a soft delete hides it everywhere until it is restored or purged.
**Lifecycle.** Anyone signed in may submit a question (`POST /api/exams/<slug>/questions/`); it is saved Unverified, numbered after the exam's last question, its embedding is queued and the exam's counts and version are refreshed (`lifecycle.recount`, which also marks the PDFs outdated). The creator may edit a question while it is Unverified (it stays Unverified); maintainers (admins or the exam's listed maintainers) may edit any question, and a maintainer's edit verifies the question at once (it also clears `previous` and deletes its source pages), and a maintainer can set a verified question back with `.../unverify/`. A change the verifier proposes and applies returns it to Unverified; `.../verify/` verifies without an edit. Delete is soft (`deleted_at`, `deleted_by`); the Deleted tab of the admin page restores or purges it. Purge removes uploaded images no other question of the exam uses, the question row, its embedding, its progress and its flags. Every write path calls `lifecycle.recount` through `settle`, which keeps counts, review badges and the PDF version current.

**Verifier changes.** The verifier agent stores a check per question (verdict, sources, proposal). For the verdicts `outdated`, `answer_differs` and `ambiguous` its proposal (text, explanation and, for multiple choice, the correct choices by exact text) is applied: the question becomes Unverified and the earlier version is kept in `previous`. `POST .../restore/` puts it back while nobody has edited the question since. A check is `stale` when the question text hash no longer matches. Checks need an exam whose provider has a documentation source (`SOURCES` in `verification.py`), and are queued on `verify-requests`.

**Concurrency.** `get_question` attaches the row's ETag as `question.version`. Edit, verify, accept, retire and delete send it back in the `If-Match` header (`load_question(pk, request)`); a save of a row that changed meanwhile fails with `QuestionChanged`, a 409 "changed by someone else". Without the header the version read at the start of the request guards that request.

**Review queues** (`GET /api/questions/browse/?preset=`): `unverified` (oldest first), `problems` (`problem=no_area|reveal_only`, `state=open|accepted|all`), `retired`. Only the exams the person maintains are shown. A problem is accepted per question (`POST .../accept/ {problem, accepted}`) without touching status or PDFs.

**Review overview** (`GET /api/review/overview/`, same access as the browse list; params `exam`, repeatable `area`, `type` and `verdict`, validated like browse; no `q`). Response: `{flag_review_count, flag_exams, counts, verifier, checks, areas}`: `flag_review_count` the open flag groups over all maintained exams (as `auth/badges/`), `flag_exams` their `{slug, code, count}` per exam; `counts` the size of every preset for the exam scope and the `area`, `type` and `verdict` filters, computed from light rows and stored checks only (so `unchecked` leaves out stale checks, and `problems` counts open problems); `verifier` is `{findings, unchecked, ok, all}` where `findings` and `unchecked` come from `counts`, `all` is the live questions in the exam, area and type scope and `ok` those with an `ok` verdict (the verdict filter does not apply to these two); `checks` is the body of `GET exams/<slug>/checks/` for a given checkable exam, else null; `areas` the body of `GET exams/<slug>/areas/` for a given exam, else null (both ignore the filters). The browse list has no counts.

**Browse list** (`GET /api/questions/browse/`, maintainers of at least one exam and admins; others 403). Params: `exam` (slug; absent means every exam the user maintains, all exams for admins; one the user cannot maintain is 403), `q` (full text like the exam list; at least 3 characters without `exam`), `preset` (`unverified` default, `problems`, `retired`, `unchecked`, `findings`, `all`), repeatable `area` (id), `type` and `verdict` (outdated, answer_differs, ambiguous, ok, inconclusive, failed), `problem` with `state` (`open` default, `accepted`, `all`) for `problems`, `page`, `page_size`. Presets: `unverified` is Unverified and not retired; `problems` the problem rows; `retired`; `unchecked` live questions of checkable exams with no check, a failed check or a check whose text hash differs from the question; `findings` live questions of checkable exams whose current verdict is outdated, answer_differs or ambiguous (stale included); `all` every live question. Retired questions appear only in `retired`. Other presets are ordered by exam code, then number. Response: `{count, next, previous, results, all_ids}`; `results` items are `{id, exam_slug, exam_code, provider_slug, question, check, problems}` where `question` is the light summary (`id, version, number, type, status, area, stem` cut to 200 characters, `retired`, `has_previous`, `can_verify`) and the whole question comes from `GET questions/<id>/` when a row is opened; `all_ids` are the ids of all matches, at most 300.

**Search.** `?q=` matches the stored `search` column (stem and answers, never the explanation); only rows without it, or whose text was cut at 4000 characters, are read from their documents. `manage.py index_search` fills the column for existing rows.

**Flags.** `POST /api/questions/<id>/flags/ {kind: retired|wrong_answer|other, reason, link?}` (reason 10 to 2000 characters, link http or https up to 500); one open flag per user, kind and question. A maintainer answers with `POST /api/flags/<exam>/<id>/resolve/ {decision: accept|deny, note, retire?}`; a denial needs a note; accepting with `retire` retires the question right after settling the flag, and the flag is reopened if the retirement fails; the decision settles every other open flag of that kind (an accepted retirement also settles open "retired" flags). Users read their own flags at `GET /api/flags/mine/` (`?exam=`, `?summary=1`), mark answers as seen with `POST /api/flags/seen/` and remove one of their own, open or answered, with `DELETE /api/flags/<exam>/<id>/`. Flags on deleted questions or exams are skipped everywhere.

**Flag conversation.** A flag holds a conversation (`messages`: id, role `user` or `maintainer`, username, text, time). `GET /api/flags/<exam>/<id>/` returns the flag with its question, `is_owner`, `can_edit` and `can_reply` to the person who raised it and to the exam's maintainers (opening it as the owner marks it seen). `PATCH` lets the owner change the reason or link of a flag that is still open (never the kind). `POST .../messages/ {text}` adds a message from the owner or a maintainer while the flag is open (at most `[flags] max_messages`); a maintainer's message or decision counts as new for the owner until they open the flag. A maintainer's decision note is stored as a message too; an older flag with only a note shows it as one.

**Retired questions** stay in the table and are hidden from practice, exam mode, progress and PDFs. List endpoints take `retired=hide|show|only` (default `hide`); `POST .../retire/ {retired, reason?}` is maintainer-only.

**Panels.** `GET /api/exams/<slug>/panels/` lists every case study and scenario with the questions that use it (id, number, status, area, retired, a 140-character preview); `PATCH .../panels/<id>/ {title, text, kind}` edits one and keeps its id, so questions stay linked (a changed `kind` is copied to their `panel_kind`). Both need an admin or the exam's maintainer. A new panel is written together with a question submission.

**Source pages.** When an import commits a PDF question, `copy_pages` copies its page renders to `uploads/sources/<exam>/<number>/p<page>.jpg`; `question_data` shows `source_pages` and `source_file` only to maintainers. Verifying or deleting the question calls `release`, so nothing outlives the review.

**Similar questions.** The search compares the draft with the embeddings of the exam; see the `ai` area for the vectors and thresholds. With no Foundry endpoint the answer is `{enabled: false}`; a Foundry failure is a 503.

## Interfaces

Endpoints (all under `/api/`, all need a sign-in): `exams/<slug>/questions/` (GET, POST), `exams/<slug>/questions/similar/`, `exams/<slug>/panels/` and `.../panels/<id>/`, `questions/<id>/` (GET, PATCH, DELETE), `questions/<id>/verify|unverify|restore|accept|retire|check|flags/`, `exams/<slug>/checks/`, `checks/selected/`, `flags/mine/`, `flags/seen/`, `flags/<exam>/<id>/` and `.../resolve/`, `review/flags/`, `review/overview/`, `questions/browse/`, `auth/badges/` (`{flag_review_count, unseen_flags}`), and the admin-only `admin/deleted/`, `admin/deleted/questions/<id>/`, `admin/deleted/restore/`, `admin/deleted/purge/` (body `{kind: question|exam|provider, id}`). The area assignment `POST exams/<slug>/questions/area/` lives in `catalog`. The list envelope is `{count, next, previous, results}`. Queue: `verify-requests`.

## Tests

`backend/exams/tests/questions/` (and `tests/core`, `tests/catalog` for shared pieces). Run `docker compose exec backend python manage.py test exams.tests.questions --parallel 4`.
