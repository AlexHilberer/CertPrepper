# Local deployment

`deployment/local/` runs the whole product on one machine with Docker Compose: the Django API, import worker, MCP server, PDF worker and React app, with PostgreSQL for tables and queues, a volume of files for blobs and a username and password login.

## Purpose

- `docker-compose.yml` starts the API, the import worker, the MCP server, the PDF worker and the frontend on an existing PostgreSQL; `docker-compose.test-db.yml` adds a PostgreSQL of its own.
- `.env.example` (not a source file, so not in the table below) lists every setting a self-hosted installation needs; copy it to `.env` in this folder.
- `backups/` (not in git) holds backup archives; an archive found there is restored on the first start of an empty system.

## Where it fits

```mermaid
flowchart LR
    Browser["Browser<br/>localhost:5173"] --> Frontend["frontend"] --> Backend["backend<br/>Django API"]
    Backend --> Postgres[("postgres<br/>tables, queues")]
    Backend --> Blobs[("blobs volume<br/>/blobs")]
    Worker["import-worker"] --> Postgres
    Worker --> Blobs
    Exporter["exporter<br/>PDF worker"] --> Backend
    MCP["mcp<br/>MCP server"] --> Postgres
    MCP --> Blobs
    Backend -.->|"MODEL_ENDPOINT"| Model["Model server<br/>Foundry-style or OpenAI-compatible"]
    Worker -.-> Model
    Archive["backups/*.zip"] -.->|"first start"| Backend
```

## Files

| File                         | What it does                                                                                                                                                                                                                                        |
| ---------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `docker-compose.yml`         | The services above; the code folders are mounted, so edits show at once. The backends are the defaults (`STORE_BACKEND=postgres`, `BLOB_BACKEND=filesystem`, `QUEUE_BACKEND=postgres`, `AUTH_PROVIDER=local`); the model settings come from `.env`. |
| `docker-compose.test-db.yml` | A PostgreSQL service for a throwaway stack or the tests, merged over `docker-compose.yml`; see PostgreSQL below.                                                                                                                                    |

## How it works

- **Start.** `docker compose up --build -d` in this folder. The API container creates the tables and the accounts from `.env`, restores the newest archive from `backups/` when the system is empty; without an archive it queues every package in `exam_questions/` as an import job (existing exams are skipped). The backend also mounts `../../ingest` read-only at `/ingest` for [`ingest/run.sh`](../../ingest/README.md).
- **Sign-in.** `AUTH_MODE=basic` (default): the `DJANGO_SUPERUSER_*` and `TEST_USER_*` accounts from `.env`. `AUTH_MODE=authentik`: sign-in through an OpenID Connect provider (`OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`, optional `OIDC_SCOPES` and `OIDC_ADMIN_EMAILS`); the password accounts then do not sign in, so set `OIDC_ADMIN_EMAILS` to give someone the admin role. The provider's redirect address is the API host's `/oidc/callback/`. When the app and the API are on two hosts, `PUBLIC_URL` is the app's address, `COOKIE_DOMAIN` the shared parent domain (for example `.example.org`) and `ALLOWED_HOSTS` lists both hosts.
- **Models.** AI features stay off until `MODEL_ENDPOINT` is set. `MODEL_PROVIDER=foundry` talks to an Azure AI Foundry compatible endpoint; `openai` talks to any OpenAI-compatible server (OpenAI, OpenRouter, Ollama). See [`backend/exams/ai/`](../../backend/exams/ai/README.md).
- **Backups.** Write an archive with `manage.py backup_data` (or download one from another installation), put it in `backups/` and start with an empty store. By hand: `docker compose exec backend python manage.py restore_data --file /backups/certprepper-<stamp>.zip` (add `--overwrite` for a system that holds data). The archive format is described in [`backend/exams/backup/`](../../backend/exams/backup/README.md).
- **Embeddings.** A start-up restore leaves out the `embeddings` table: the vectors of the full bank are large. Duplicate detection needs them; with a model configured, `docker compose exec backend python manage.py embed_questions` rebuilds them (or restore a smaller archive with `--skip-tables` unset).
- **Data.** Tables and queues live in the PostgreSQL (with `docker-compose.test-db.yml` in the Docker volume `certprepper_postgres`), blobs (pictures, uploads, PDFs, backups) in `certprepper_blobs`; `docker compose down -v` deletes both.

## PostgreSQL

`docker-compose.yml` runs the stack on a PostgreSQL that already exists: it joins the API, worker and MCP server to the Docker network `central_postgres` (an external network) and publishes the API on host port 8010. `POSTGRES_DSN` in `.env` names the server, for example `postgresql://certprepper:<password>@central-postgres:5432/certprepper`; a plain `docker compose up -d --build --wait` is all a deployment runs. `DEBUG=0` and a random `DJANGO_SECRET_KEY` in `.env` switch off development mode; then the API sets secure cookies, so sign-in needs HTTPS in front of it.

`docker-compose.test-db.yml` adds a PostgreSQL of its own (the service `postgres`, the volume `certprepper_postgres`) and points the services at it, so no network and no `POSTGRES_DSN` are needed. `COMPOSE_FILE=docker-compose.yml:docker-compose.test-db.yml` in `.env` (set in `.env.example`) makes plain `docker compose` commands use both files; remove it from the `.env` of a deployment.

## Interfaces

| What       | Where                                                                            |
| ---------- | -------------------------------------------------------------------------------- |
| App        | http://localhost:5173                                                            |
| API        | http://localhost:8010/api/                                                       |
| MCP server | http://localhost:8001/mcp                                                        |
| PostgreSQL | `central_postgres` network, or inside the compose network with the test database |

## Testing

The frontend shows the generic CertPrepper logo. Set `VITE_BRAND=previsionz` (in `.env` or in front of `docker compose up -d frontend`) to show the Previsionz logo instead.

Backend tests run in the `backend` container: `docker compose up -d --wait postgres && docker compose run --rm --no-deps backend python manage.py test --parallel 4`. The frontend, the PDF worker and the README checker are described in the [root README](../../README.md#commands).
