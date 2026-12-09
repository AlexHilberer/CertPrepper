# Exports

## Purpose

The API side of PDF export: Learners download pre-built PDFs of an exam (questions only, with solutions, with solutions and explanations); this package decides which PDFs an exam offers, tracks their state, and queues builds for the PDF worker. It does not render anything itself.

## Where it fits

Layer `exports`, beside `practice`, `imports` and `admin_api`, above `questions` and `catalog`. It imports from `core`, `store`, `accounts` and `catalog`. It is imported by `urls.py` and by `media/blobs.py` (the PDF download names the file from the record's options with `variants.file_label`). The worker that builds the PDF is a separate program in `/exporter`; the two only meet through the service API in `service.py`.

## Files

| File             | What it does                                                                                                                                                                                                                                                                                                                                                                                             |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `urls.py`        | Routes of the per-exam PDF list and refresh, of the admin overview and refresh and of the exporter's service API.                                                                                                                                                                                                                                                                                        |
| `fingerprint.py` | `fingerprint(exam, options)`: a hash of what a PDF with these options shows (the design version, the exam's code, title and provider, the questions it holds by content hash, their case studies and areas) and `DESIGN_VERSION`, which is bumped whenever a template changes.                                                                                                                           |
| `variants.py`    | Option defaults and validation (`normalize`), the cache key (`key_of`), the state of a PDF (`state_of`), queueing a build (`request_export`), the variants an exam offers (`variants_for`), `normalized` / `variant_key` of a variant, `file_fields` (key, state, file time and link), `queue_exports` (force-build every variant of an exam, or only the stale ones), file labels and `variant_status`. |
| `views.py`       | The four endpoints over `variants.py`.                                                                                                                                                                                                                                                                                                                                                                   |
| `service.py`     | The exporter's storage as an API (service token only): `next` leases a request, `done` acknowledges it, `records/<exam>/<key>/` merges status fields into the record, `pdf/<provider>/<exam>/<key>/` stores the file.                                                                                                                                                                                    |

## How it works

```mermaid
flowchart LR
  A["POST exports"] --> B["request_export"]
  B --> C[("exports table: queued")]
  B --> D[["export-requests queue"]]
  D --> E["PDF worker"]
  E --> F[("exports container: PDF")]
  E --> G[("exports table: ready or failed")]
  H["GET exports"] --> G
```

**Identity.** A PDF is identified by `key_of(options)`: the first 16 hex characters of the SHA-1 of the sorted, normalized options. `normalize` fills defaults (`solutions` false, `explanations` true, `unverified` false, `order` area, `case_studies` appendix, `scenarios` inline, empty `area`, `context` and `type` filters) and validates them; `explanations` is forced off when `solutions` is off. Two requests that mean the same thing therefore share one file at `<provider>/<exam>/<key>.pdf`.

**Variants.** `variants_for(exam)` crosses the three content variants with the placements of the panel kinds the exam actually has (`exam.counts` has `case_study` and `scenario`): appendix or inline for case studies, inline or appendix for scenarios. An exam without panels has 3 PDFs, one with both kinds has 12. `variants_for(exam, True)` gives the same list with `unverified: true` (every unverified question) and `variants_for(exam, owner=username)` the list with `owner` set (the verified questions plus the unverified ones that person created); both kinds are never pre-built and not in the weekly rebuild. `owner` is only part of the options when set, always taken from the signed-in user, so each person has their own keys and files; a PDF with an `owner` is downloadable only by that person and admins.

**States** (`state_of`): `missing` (no record, or a queued or building request older than 2 hours), `building` (queued or building), `failed` (the worker stored an error of up to 2,000 characters), `ready` (the stored `source_version` equals the `fingerprint` of the record's options) and `outdated` (a file exists but something it shows changed since; it is still downloadable). Without area, context, type or owner filters the fingerprint reads the digest the exam keeps (`Exam.digest`, refreshed by `lifecycle.recount` from the questions' content hashes and the case studies), so listing the PDFs of every exam needs no scan of the questions and no read per PDF (the provider name comes from the cached catalog list); with filters or an owner, and for an exam whose digest is empty, it reads the questions. The fingerprint covers only what the PDF holds, so unverified activity never outdates a verified-only PDF, while editing, verifying, retiring or deleting an included question, a case study, an area or the exam's title, or a new `DESIGN_VERSION`, does. The worker stores the fingerprint it asks for (`GET admin/exports/<slug>/<key>/fingerprint/`) as `source_version`.

**Built on request.** A PDF with unverified questions (all of them, or the person's own) is built again on every request, never twice at once (a request while one is queued or building just waits for it), so the person always gets the current questions; the earlier build stays downloadable until the new one replaces it. A person keeps one PDF of their own unverified questions per exam: asking for another variant of the same exam removes the earlier one (`drop_superseded`), while PDFs of different exams build side by side. The weekly refresh (`admin/exports/refresh/` with mode `outdated`) removes PDFs with unverified questions that were built more than 30 days ago (`purge_expired`, `ON_REQUEST_KEEP`; the answer carries `purged`); the ready-made PDFs are kept.

**Who may build.** Any signed-in user may request an unverified variant, for all unverified questions or for their own (queued once, rebuilt when outdated). Only admins may build the ready-made variants, refresh all of an exam, or run the admin refresh; others get a 403 for a ready-made key and a 400 for an unknown key.

**Hand-over.** `request_export` writes an `ExportRecord` (status `queued`, keeping the previous file's version, time and size so an old PDF stays downloadable) and sends `{exam, provider, key, options, requested_at}` to the queue. If sending fails the record becomes `failed` with "Could not queue the build". Unless forced, a `ready` or `building` PDF is not queued again. The worker takes the message, reads the exam through the API, builds the PDF, stores it and updates the record. Two admins asking for the same ready-made PDF force two builds; only non-admin requests are deduplicated.

## Interfaces

All under `/api/`, signed in:

- `GET exams/<slug>/exports/` (`?unverified=1` for all unverified questions, `?unverified=own` for the person's own): `{variants: [{key, content, label, case_studies, scenarios, state, options, error, generated_at, size, url}]}`
- `POST exams/<slug>/exports/` `{key}`: queues one build, 202
- `GET admin/exports/<slug>/<key>/fingerprint/` (admin and the worker): `{fingerprint}` of that record
- `POST exams/<slug>/exports/refresh/` (admin): rebuilds every ready-made variant of the exam
- `GET admin/exports/` (admin): every exam with its variants
- `POST admin/exports/refresh/` (admin) `{mode: outdated|all, exam?}`: `outdated` queues missing, outdated and failed ones, `all` everything; `outdated` also removes the expired PDFs with unverified questions; returns `{queued, purged}`. The weekly job uses `outdated`.
- Download: `/api/exports/<provider>/<exam>/<key>.pdf` (served by `media`).

Table `exports` (partition = exam slug, row = key); queue `export-requests`; blob container `exports`. Rebuilding every PDF is expensive (a build takes 60 to 120 seconds on the worker), so the admin refresh defaults to `mode: outdated`.

## Tests

`backend/exams/tests/exports/`. Run `docker compose exec backend python manage.py test exams.tests.exports --parallel 4`.
