# catalog

Providers, exams and their areas: the lists and detail pages the home screen and the exam landing page show, plus the endpoints that create and edit them.

## Purpose

The area serves the provider and exam lists, the exam detail with its counts, the admin endpoints that create and edit providers and exams, the provider levels and the area editor of an exam.

## Where it fits

It is on the fourth level of [`exams/`](../README.md). It may import `core`, `store`, `accounts` (permissions) and `exams.store.records` for the dataclasses. `questions`, `practice`, `imports`, `exports`, `assistants` and the management commands import it, mostly `lookups.load_exam` and the serializers. Its routes are in `urls.py`, included by `exams/urls.py`.

## Files

| File | What it does |
|------|--------------|
| `admin_serializers.py` | Validation and creation of providers (name, website, logo), exams (provider, code, title, description, official page, areas), exam edits and a provider's ordered levels. |
| `area_views.py` | `GET` and `PUT` of an exam's areas and `POST` to give one question an area. |
| `lookups.py` | `load_exam(slug)` and `load_provider(slug)`: the record or a 404. |
| `serializers.py` | The API shapes of providers, exams and the exam detail (areas via `area_list`, contexts, type and status counts, panels). |
| `urls.py` | The routes of this area, including the public health check. |
| `views.py` | Health, provider and exam lists, provider levels, exam detail, edit and delete. |

## How it works

- **Lists and detail.** `GET /api/providers/` returns every provider with exam and question counts, `GET /api/exams/` every exam with its provider name, `GET /api/exams/<slug>/` the detail. The detail scans the exam's light question rows once and derives area counts (an extra entry with id `"none"` for questions without an area), context counts (`case_study`, `scenario`, `none`), type counts and status counts; `verified_only=1` scopes the counts to verified questions, and with `own_unverified=1` also to the unverified ones the person created; `own_unverified_count` is how many of those exist. The counts of an exam are denormalized in `Exam.counts` and kept fresh by `store.lifecycle.recount`; exam edits and area changes go through `catalog.update_exam`, so they never overwrite the counts.
- **Who may do what.** Anyone signed in reads.
  - Admins only: create a provider or exam, edit a provider's levels, retire an exam (`is_retired`), rename it (`code`, `title`) and delete.
  - Admins or a maintainer of that exam: the other edits of an exam (description, official page, level).
  - A rename keeps the exam's address, no other exam may carry the same code, and its PDFs turn outdated.
  - Deletes are soft (`lifecycle.soft_delete_exam` and `soft_delete_provider`); restoring and purging live in the admin area.
- **Slugs.** A provider's slug is the slugified name, an exam's the slugified code. A code is refused when it exists, also when a deleted exam still holds it; an admin must restore or purge that exam first.
- **Areas.** An exam keeps `areas` as `[{id, name, position}]`; ids are numbers per exam taken from a counter (`take_area_id`) and are never reused. `PUT /api/exams/<slug>/areas/` takes the whole ordered list: known ids are kept (a rename), entries without an id are new, names must be distinct. Maintainers of the exam and admins may rename, add and reorder; only admins may remove an area. The questions of a removed area (deleted ones too) get area 0 ("none"), each saved with its version so a concurrent edit is kept (one retry; a question that changed twice stays as it is and is listed in the response as `skipped`). `POST /api/exams/<slug>/questions/area/` `{number, area_id}` sets one question's area without changing its review status.
- **Levels.** A provider has an ordered list of `levels` in its own words (at most 8, each up to 40 characters, distinct). `PATCH /api/providers/<slug>/` `{levels: [{name, was?}]}` renames a level (`was` names the old one so its exams follow); a removed level moves its exams to "no level". An exam's `level` must be one of its provider's levels.

```mermaid
flowchart LR
    Views["views.py, area_views.py"] --> AdminSer["admin_serializers.py"]
    Views --> Ser["serializers.py"]
    Views --> Lookups["lookups.py"]
    Lookups --> Store[("store: providers, exams")]
    Views --> Perm["accounts.permissions"]
```

## Interfaces

- Endpoints under `/api/`: `GET health/` (public, returns `{status, build}`; it also reads the provider table once, so the storage client and token are warm after a cold start, and answers even when that read fails), `GET` and `POST providers/`, `PATCH` and `DELETE providers/<slug>/`, `GET providers/<slug>/exams/`, `GET` and `POST exams/`, `GET`, `PATCH` and `DELETE exams/<slug>/`, `GET` and `PUT exams/<slug>/areas/`, `POST exams/<slug>/questions/area/`.
- Tables (through `store`): `providers`, `exams`. Provider logos go to the `uploads` container under `providers/`.
- The health `build` value comes from `exams/build_info.py`, written by the deploy script; locally it is `dev`.

## Tests

`../tests/catalog/` covers the API, the admin endpoints, areas, the exam detail and the consistency of stored data.

```bash
docker compose exec backend python manage.py test --parallel 4 exams.tests.catalog
```
