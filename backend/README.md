# backend

The CertPrepper API: a Django 5.2 and Django REST Framework 3.16 project that serves JSON only.

## Purpose

The backend has no Django admin site and no relational database; data lives in Azure Table, Blob and Queue storage. It runs as a development server in Docker Compose, as an Azure Functions app in Azure, and its management commands run as the background jobs.

## Where it fits

It sits between the browser (the React app in [`../frontend/`](../frontend/README.md), which reaches it through `/api`) and the storage. The PDF worker in [`../exporter/`](../exporter/README.md) reads questions through this API and writes finished PDFs to storage. The Azure edition packages this folder into the Function and into the job images.

```mermaid
flowchart LR
    Browser["Browser (frontend)"] -->|"/api"| API["backend API (exams/)"]
    Exporter["PDF worker (exporter)"] -->|"service token"| API
    Assistant["AI assistant"] --> MCP["mcp_server/"]
    MCP --> Data["exams/ data layer"]
    API --> Data
    Data --> Storage[("Azure Table, Blob and Queue storage")]
    Jobs["management commands (jobs)"] --> Data
```

## Files

| File | What it does |
|------|--------------|
| `Dockerfile` | The development and job image: Python 3.12, poppler (to render PDF pages) and the three requirements files; on start it creates the storage and the users, imports the question banks from `/data` once, then runs the dev server. |
| `manage.py` | Django's command line; every management command is described in [`exams/management/`](exams/management/README.md). |
| `requirements.txt` | Runtime packages: Django, Django REST Framework, the Azure storage and identity libraries, msal, azure-functions, numpy, pillow. |
| `requirements-backup.txt` | `pyarrow` for the Parquet files of the backup archive; the dev and importer images install it, the Function does not. |
| `requirements-mcp.txt` | Extra packages for the MCP server (`mcp`, `uvicorn`); the dev image installs them, the Function and job images do not. |
| `run_manage.sh` | Runs `manage.py` with the arguments in `MANAGE_ARGS`, because Container Apps jobs cannot pass arguments that start with a dash. |

## How it works

- [`config/`](config/README.md) holds the Django settings, the root URL file and the tunable limits in `system.toml`.
- [`exams/`](exams/README.md) is the single Django app, split into area packages with a fixed direction of dependencies.
- [`mcp_server/`](mcp_server/README.md) is a separate ASGI application for assistants; it reuses the data layer of `exams/`.
- Code that the Function imports must not import `mcp`, because the Function image does not install it.

## Interfaces

Environment variables decide where the backend stores data (`STORAGE_CONNECTION_STRING` for the Azurite emulator, `STORAGE_ACCOUNT_NAME` with a managed identity in Azure) and how people sign in (`AUTH_MODE`); the full list is in the [config README](config/README.md). The Function reports its build id at `/api/health/`.

## Tests

```bash
docker compose up -d azurite
docker compose exec backend python manage.py test --parallel 4
```

The tests need Azurite and give each test its own tables and containers, so they can run in parallel. See [`exams/tests/`](exams/tests/README.md).
