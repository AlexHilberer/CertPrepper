# exams

The Django application behind CertPrepper (its app label is `exams`): every feature of the API, one package per area.

## Purpose

The app also holds the management commands, the backup tooling and the tests. Each area owns its endpoints, its validation and its rules; all data access goes through the `store` package.

## Where it fits

The root URL file [`../config/urls.py`](../config/README.md) mounts this app's `urls.py` under `/api/`. Packages depend on each other in one direction only: a package may import only from a package above it in the diagram, never from one at its own level. Imports are absolute (`exams.<area>.<module>`).

```mermaid
flowchart TB
    core --> store
    store --> ai
    store --> accounts
    ai --> catalog
    accounts --> catalog
    catalog --> questions
    questions --> study
    questions --> imports
    questions --> exports
    questions --> admin_api
    study --> assistants
    imports --> assistants
    exports --> assistants
    admin_api --> assistants
    assistants --> media
```

An arrow leads from a package to the packages that import it; a package may import every package above it, not only its neighbour. `management/`, `backup/`, `peersync/` and `tests/` are tooling on top and may use anything. `tests/architecture/test_layers.py` reads every import and fails on an upward or sideways one. The separate [`../mcp_server/`](../mcp_server/README.md) package may use `core`, `store`, `ai`, `accounts`, `catalog`, `questions`, `study` and `assistants`.

## Files

| File      | What it does                                                                                     |
| --------- | ------------------------------------------------------------------------------------------------ |
| `apps.py` | The Django app configuration (`exams`).                                                          |
| `urls.py` | Includes the `urls.py` of every area; it is the only place the areas are assembled into one API. |

## Areas

| Area                                  | Responsibility                                                                                                              |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| [`core/`](core/README.md)             | Small shared helpers: input parsing, error types, image rules, text cleaning, boilerplate sentences                         |
| [`store/`](store/README.md)           | The data layer over tables, blobs and queues (PostgreSQL and a blob folder by default)                                      |
| [`ai/`](ai/README.md)                 | Model clients (chat, embeddings), duplicate-detection text, prompts                                                         |
| [`accounts/`](accounts/README.md)     | Users, sign-in modes, roles and permissions                                                                                 |
| [`catalog/`](catalog/README.md)       | Providers, exams, areas and exam descriptions                                                                               |
| [`questions/`](questions/README.md)   | Questions: submit, edit, review, verify, retire, flags, trash, the public format in [`schema/`](questions/schema/README.md) |
| [`study/`](study/README.md)           | Study modes: practice progress, exam mode, attempt history and the shared study record                                      |
| [`imports/`](imports/README.md)       | Bulk import of PDF, JSON and ZIP files and the question banks                                                               |
| [`exports/`](exports/README.md)       | Requests and state of the offline PDFs                                                                                      |
| [`admin_api/`](admin_api/README.md)   | Statistics, the activity log and the backup list for the Admin page                                                         |
| [`assistants/`](assistants/README.md) | The question assistant, the voice page and the data behind the MCP server                                                   |
| [`media/`](media/README.md)           | Uploads and streaming of pictures and PDFs behind the login                                                                 |
| [`backup/`](backup/README.md)         | Backing up and restoring all data                                                                                           |
| [`peersync/`](peersync/README.md)     | Keeping the questions and the people's data of two systems in step (the engine of the sync job)                            |
| [`management/`](management/README.md) | Management commands, also the entry points of the background jobs                                                           |
| [`tests/`](tests/README.md)           | The test suite, mirroring the areas                                                                                         |

## How it works

A request reaches a view in one area, which reads or writes through `store/` (never through a storage driver directly) and answers JSON. Slow work is not done in the request: the view puts a message on a queue (`import-jobs`, `import-commit`, `import-embed`, `export-requests`, `verify-requests`, `backup-requests`) and a worker, a compose service, does it. A gateway in front of the API may cut a request at 45 seconds, so anything that can take longer is queued and polled.

## Tests

```bash
docker compose exec backend python manage.py test --parallel 4
docker compose exec backend python manage.py test exams.tests.questions
```
