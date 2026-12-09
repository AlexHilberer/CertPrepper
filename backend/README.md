# backend

The CertPrepper API: a Django 5.2 and Django REST Framework 3.16 project that serves JSON only.

## Purpose

The backend has no Django admin site and no relational database; data lives in tables, blobs and queues behind neutral interfaces (PostgreSQL and a blob folder by default). It runs as a development server in Docker Compose, and its management commands run as the background jobs.

## Where it fits

It sits between the browser (the React app in [`../frontend/`](../frontend/README.md), which reaches it through `/api`) and the storage. The PDF worker in [`../exporter/`](../exporter/README.md) reads questions through this API and writes finished PDFs to storage.

```mermaid
flowchart LR
    Browser["Browser (frontend)"] -->|"/api"| API["backend API (exams/)"]
    Exporter["PDF worker (exporter)"] -->|"service token"| API
    Assistant["AI assistant"] --> MCP["mcp_server/"]
    MCP --> Data["exams/ data layer"]
    API --> Data
    Data --> Storage[("Tables, blobs and queues")]
    Jobs["management commands (jobs)"] --> Data
```

## Files

| File                      | What it does                                                                                                                                                                                                                       |
| ------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Dockerfile`              | The development and job image: Python 3.12, poppler (to render PDF pages) and the three requirements files; on start it creates the storage and the users, imports the question banks from `/data` once, then runs the dev server. |
| `manage.py`               | Django's command line; every management command is described in [`exams/management/`](exams/management/README.md).                                                                                                                 |
| `requirements.txt`        | Runtime packages: Django, Django REST Framework, psycopg (PostgreSQL), numpy, pillow.                                                                                                                                              |
| `requirements-backup.txt` | `pyarrow` for the Parquet files of the backup archive; the dev image installs it.                                                                                                                                                  |
| `requirements-mcp.txt`    | Extra packages for the MCP server (`mcp`, `uvicorn`); the dev image installs them.                                                                                                                                                 |
| `run_manage.sh`           | Runs `manage.py` with the arguments in `MANAGE_ARGS`, because some job runners cannot pass arguments that start with a dash.                                                                                                       |

## How it works

- [`config/`](config/README.md) holds the Django settings, the root URL file and the tunable limits in `system.toml`.
- [`exams/`](exams/README.md) is the single Django app, split into area packages with a fixed direction of dependencies.
- [`mcp_server/`](mcp_server/README.md) is a separate ASGI application for assistants; it reuses the data layer of `exams/`.
- Code outside `mcp_server/` must not import `mcp`, because only the dev image installs it.

## Interfaces

Environment variables decide where the backend stores data (`STORE_BACKEND`, `BLOB_BACKEND`, `QUEUE_BACKEND`, `POSTGRES_DSN`, `BLOB_ROOT`) and how people sign in (`AUTH_PROVIDER`); each backend and provider is a short name or a dotted class path, so another edition can plug in its own. The full list is in the [config README](config/README.md). The API reports its build id at `/api/health/`.

## Tests

```bash
cd deployment/local
docker compose up -d postgres
docker compose run --rm --no-deps backend python manage.py test --parallel 4
```

The tests run against PostgreSQL and a blob folder and give each test its own tables and containers, so they can run in parallel. See [`exams/tests/`](exams/tests/README.md).
