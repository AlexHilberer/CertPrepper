# Local deployment

`deployment/local/` runs the whole product on one machine with Docker Compose: the same Django API, import worker, MCP server, PDF worker and React app as in Azure, with the Azurite storage emulator in place of Azure Storage and a username and password in place of Static Web Apps.

## Purpose

- `docker-compose.yml` starts Azurite, the API, the import worker, the MCP server, the PDF worker and the frontend.
- `.env.example` (not a source file, so not in the table below) lists every setting a self-hosted installation needs; copy it to `.env` in this folder.
- `backups/` (not in git) holds backup archives; an archive found there is restored on the first start of an empty system.

## Where it fits

```mermaid
flowchart LR
    Browser["Browser<br/>localhost:5173"] --> Frontend["frontend"] --> Backend["backend<br/>Django API"]
    Backend --> Azurite[("Azurite<br/>tables, blobs, queues")]
    Worker["import-worker"] --> Azurite
    Exporter["exporter<br/>PDF worker"] --> Backend
    Exporter --> Azurite
    MCP["mcp<br/>MCP server"] --> Azurite
    Backend -.->|"MODEL_ENDPOINT"| Model["Model server<br/>Foundry or OpenAI-compatible"]
    Worker -.-> Model
    Archive["backups/*.zip"] -.->|"first start"| Backend
```

## Files

| File                 | What it does                                                                                                                                   |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `docker-compose.yml` | The services above; the code folders are mounted, so edits show at once. `AUTH_MODE` is fixed to `local`; the model settings come from `.env`. |

## How it works

- **Start.** `docker compose up --build -d` in this folder. The API container creates the storage and the accounts from `.env`, restores the newest archive from `backups/` when the system is empty; without an archive it queues every package in `exam_questions/` as an import job (existing exams are skipped).
- **Sign-in.** The `DJANGO_SUPERUSER_*` and `TEST_USER_*` accounts from `.env`; nothing about Microsoft Entra is needed.
- **Models.** AI features stay off until `MODEL_ENDPOINT` is set. `MODEL_PROVIDER=foundry` talks to an Azure AI Foundry account; `openai` talks to any OpenAI-compatible server (OpenAI, OpenRouter, Ollama). See [`backend/exams/ai/`](../../backend/exams/ai/README.md).
- **Backups.** Download an archive from Azure (or write one with `manage.py backup_data`), put it in `backups/` and start with an empty store. By hand: `docker compose exec backend python manage.py restore_data --file /backups/certprepper-<stamp>.zip` (add `--overwrite` for a system that holds data). The archive format is described in [`backend/exams/backup/`](../../backend/exams/backup/README.md).
- **Embeddings.** A start-up restore leaves out the `embeddings` table: the vectors of the full bank are about 350 MB and Azurite's table store cannot serialise that much. Duplicate detection needs them; with a model configured, `docker compose exec backend python manage.py embed_questions` rebuilds them (or restore a smaller archive with `--skip-tables` unset).
- **Data.** Azurite keeps its data in the Docker volume `certprepper_azurite`; `docker compose down -v` deletes it.

## Interfaces

| What       | Where                                  |
| ---------- | -------------------------------------- |
| App        | http://localhost:5173                  |
| API        | http://localhost:8000/api/             |
| MCP server | http://localhost:8001/mcp              |
| Azurite    | ports 10000 (blobs) and 10002 (tables) |

## Testing

The frontend shows the generic CertPrepper logo. Set `VITE_BRAND=previsionz` (in `.env` or in front of `docker compose up -d frontend`) to show the Previsionz logo instead.

Backend tests run in the `backend` container: `docker compose exec backend python manage.py test --parallel 4`. The frontend, the PDF worker and the README checker are described in the [root README](../../README.md#commands).
