# Backend tests

The Django test suite of the backend.

## Purpose

The tests run against the real default backends (PostgreSQL tables and queues, a folder for blobs), so they exercise the storage code paths for real; the hosted AI models are replaced by fakes.

## Where it fits

It is tooling on top of every layer, like [`management/`](../management/README.md) and [`backup/`](../backup/README.md): tests may import anything, and nothing imports them. The folders mirror the areas of [`exams/`](../README.md). `architecture/` keeps the area structure honest.

## Files

| File             | What it does                                                                                                                                                                               |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `accounts/`      | Sign-in (the local provider and the provider hook), permissions, preferences, `ensure_users`.                                                                                              |
| `admin_api/`     | The statistics, activity log, user analysis and backup endpoints.                                                                                                                                         |
| `ai/`            | The chat and embeddings clients, deployments, similarity text, image-to-Markdown conversion.                                                                                               |
| `architecture/`  | `test_layers.py`: the dependency rules between the areas.                                                                                                                                  |
| `assistants/`    | The question assistant, voice turns, the assistant data layer and the MCP server.                                                                                                          |
| `catalog/`       | Providers, exams, areas, exam detail, data consistency.                                                                                                                                    |
| `core/`          | Input parsing, boilerplate removal and tallies.                                                                                                                                            |
| `exports/`       | The PDF export variants, keys, states and endpoints.                                                                                                                                       |
| `fixtures/`      | The fixture bank as an upload package: `providers.json` and `microsoft/demo-100/exam.json` (v2).                                                                                           |
| `imports/`       | Bulk import: JSON, ZIP and PDF flows, duplicates, commit, uploads in pieces, the package upload command.                                                                                   |
| `media/`         | Uploads, crop records and file streaming.                                                                                                                                                  |
| `peersync/`      | The planner on small snapshots (pairing, conflicts, people, documents) and two systems simulated with two storage prefixes. |
| `pdf_samples.py` | `make_pdf` (tiny valid PDFs: text pages and blank pages that poppler reads as scans) and `item` (a model-extracted PDF item) for the PDF import tests.                                     |
| `study/`         | Study record, exam composition, progress and attempts, one folder per mode.                                                                                                                |
| `questions/`     | Question endpoints, validation, flags, problems, trash, panels, question edits, the public format.                                                                                         |
| `store/`         | Concurrency (ETags), import records, table scans, search index, and `test_contract_*.py`: one contract per table, blob and queue interface, run against whichever backends are configured. |
| `support.py`     | `StorageTestCase`, helpers to make users, exams and questions, log in, load the fixture bank and queue an import, plus shared import samples and request helpers.                          |
| `tooling/`       | Backup and restore, package export, model settings, the verify commands and the `system.toml` consistency check.                                                                           |

## How it works

```mermaid
flowchart LR
    Test["test case (StorageTestCase)"] --> Setup["setUp: random STORAGE_PREFIX, AUTH_PROVIDER local"]
    Setup --> Create["create tables, containers, queues"]
    Create --> Stores[("configured backends")]
    Test --> Cleanup["cleanup: delete everything with the prefix"]
    Cleanup --> Stores
```

- **Isolation.** `StorageTestCase.setUp` overrides `STORAGE_PREFIX` with a random value and `AUTH_PROVIDER` with `local`, creates the storage and registers a cleanup that deletes every table, container and queue. Tests never share state and can run in parallel. `extra_settings` on a subclass adds more overrides.
- **Helpers.** `make_user`, `make_staff` (a maintainer, a reader and an admin of an exam), `login` and `as_user` (a signed-cookie session), `add_exam`, `add_question`, `change_question`, `area_id`, `start_import` (queues a zip job) and `import_fixtures` keep the tests short. `import_fixtures` loads the fixture package with `upload_packages --inline --auto-approve` as a temporary admin, then clears creator and verifier of questions 1 to 3, gives question 2 no area and question 3 a picture-only answer. `support.py` also offers `example_zip`, `make_zip`, `EXAMPLE`, `AREAS`, `PNG`, `JPEG`, `json_post`, `json_patch`, `http_error`, `response` (a mocked HTTP response) and `choice_question`.
- **Fake models.** With `FOUNDRY_ENDPOINT=fake`, `llm.chat` calls a handler the test sets and embeddings use a local word-based embedder.
- **Storage backends.** `store/clients.py` builds one backend per kind for the process, so tests reuse connections; each parallel worker runs against the same PostgreSQL and its own prefix.
- **Architecture tests** (`architecture/test_layers.py`): every top-level module or package of `exams/` must belong to an area or be tooling; an area may import only from an area with a lower number (`core` 0, `store` 1, `ai` and `accounts` 2, `catalog` 3, `questions` 4, `practice`, `imports`, `exports` and `admin_api` 5, `assistants` 6, `media` 7) and only with absolute imports; `core` and `store` import nothing above themselves; and `backend/mcp_server` may import only `core`, `store`, `ai`, `accounts`, `catalog`, `questions`, `practice` and `assistants`.
- **Scope.** The tests cover the backends that are configured; an edition with its own backends runs the same contract tests against them.

## Tests

Run from `deployment/local` with the postgres service up (`docker compose up -d postgres`); without it every storage test fails at setup.

```bash
docker compose run --rm --no-deps backend python manage.py test --parallel 4  # everything, about a minute
docker compose run --rm --no-deps backend python manage.py test exams.tests.questions  # one area
docker compose run --rm --no-deps backend python manage.py test exams.tests.questions.test_flags  # one file
```

The whole suite runs in parallel; serially it takes about four times as long. The MCP tests need the `mcp` package, which the dev image installs. The frontend tests (`docker compose exec frontend npm test`) and the exporter tests (`docker compose exec exporter pytest -q`) are separate. A new test goes next to the area whose behaviour changed, subclasses `StorageTestCase` when storage is involved and stays offline and independent.
