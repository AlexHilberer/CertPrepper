# CertPrepper

A self-hostable certification exam trainer. Learners practise exams from curated question banks, take timed mock exams and download PDFs; maintainers keep the questions correct with the help of AI models. The system covers the full path from your own notes or a PDF of questions to a verified, searchable, exportable question.

![Start page](docs/images/home.png)

## Highlights

- **Three study modes per exam.** Continuous practice (five question types: multiple choice, dropdown, drag and drop, yes/no statements, custom; filters, shuffle, remembered answers), a timed mock exam (case study, scenario, pass mark, scoring per area, attempt history) and index cards (one question at a time, drawn by Leitner box so weak questions come back more often).
- **Your own tags and memory.** Tag any question and mark it as difficult; filter practice and index cards by your tags, the difficult mark or how well you know a question (New, Poor, Medium, Good); the exam always draws at random from all verified questions. A statistics page shows good, partial and wrong answers per mode and question, and every record can be deleted per question, per mode or all at once. Questions can be hidden for yourself only (admins see which ones people hide), the exam can favour poorly known and difficult questions, and exam and index cards can include unverified questions.
- **Bulk import from PDF or ZIP.** A multimodal model reads a PDF of your own notes or questions (for example from Udemy); every candidate is validated, compared with the exam's existing questions by meaning, reviewed by the uploader and added as unverified. See the [import pipeline](docs/architecture.md#import-pipeline).
- **Question quality.** Verified and unverified states, flags, retire and restore, side-by-side comparison with the previous version, and a verifier agent that checks questions against official documentation.
- **Assistants.** An MCP server lets Claude, ChatGPT or any MCP client practise one question at a time; an in-editor assistant turns a pasted picture or description into a question.
- **Offline PDFs** laid out with WeasyPrint: questions only, with solutions, or with explanations.
- **Operations.** One Parquet archive per backup with a weekly job and an admin button, restore into a fresh system, runs from one Docker Compose file.
- Dark and light themes, a mobile layout, password sign-in (other sign-in providers plug in).

| Practice                                  | Exam mode                               |
| ----------------------------------------- | --------------------------------------- |
| ![Practice](docs/images/practice.png)     | ![Exam mode](docs/images/exam-mode.png) |
| **Study tiles**                           | **Index cards**                         |
| ![Study tiles](docs/images/study.png)     | ![Index cards](docs/images/cards.png)   |
| **Statistics**                            | **Settings**                            |
| ![Statistics](docs/images/statistics.png) | ![Settings](docs/images/settings.png)   |
| **Review**                                | **Import**                              |
| ![Review](docs/images/review.png)         | ![Import](docs/images/import.png)       |

## Architecture

```mermaid
flowchart TB
    Browser["Browser<br/>React app"] --> API["Backend<br/>Django + DRF"]
    API --> Store[("PostgreSQL<br/>tables, queues")]
    API --> Blobs[("Blob folder<br/>pictures, PDFs, backups")]
    API --> Model["Model server<br/>OpenAI-compatible or Foundry-style"]
    Worker["import-worker"] --> Store
    Worker --> Model
    Exporter["exporter<br/>PDF worker"] -->|"service token"| API
    Assistant["AI assistants"] --> MCP["MCP server"] --> Store
```

| Layer    | Technology                                                                                                                     |
| -------- | ------------------------------------------------------------------------------------------------------------------------------ |
| Frontend | React 18, Vite, plain JavaScript and CSS, Vitest, Playwright checks                                                            |
| API      | Python 3.12, Django 5 and Django REST Framework, JSON only                                                                     |
| Data     | PostgreSQL for tables and queues, files under `BLOB_ROOT` for blobs; each behind an interface that another edition can replace |
| Models   | Any OpenAI-compatible server (`MODEL_PROVIDER=openai`) or a Foundry-style endpoint (`foundry`)                                 |
| Jobs     | An import worker (`process_imports --forever`) and a PDF worker (HTML laid out with WeasyPrint) in their own containers               |

More diagrams (data model, sign-in, backup, deployment) are on the [architecture page](docs/architecture.md); the reasons behind the choices are in [design decisions](docs/design-decisions.md).

## Quick start

CertPrepper runs on your own machine with Docker Compose.

You need Docker.

```bash
cd deployment/local
cp .env.example .env          # set the passwords, optionally the model; it starts a PostgreSQL of its own (see deployment/local)
docker compose up --build -d
```

The first start creates the tables and the accounts from `.env`, restores the newest backup archive from `deployment/local/backups/` when there is one (otherwise it queues every package in `exam_questions/` as an import job). New packages are imported with [`ingest/run.sh`](ingest/README.md), which skips what the bank already holds.

| What       | Where                      |
| ---------- | -------------------------- |
| App        | http://localhost:5173      |
| API        | http://localhost:8010/api/ |
| MCP server | http://localhost:8001/mcp  |

Sign in with the `DJANGO_SUPERUSER_*` (admin) or `TEST_USER_*` account from `.env`.

The stack has one container per service: `postgres`, `backend`, `import-worker`, `mcp`, `exporter` and `frontend`. AI features stay off until `MODEL_ENDPOINT` is set; see [Configuration](#configuration).

## Repository map

Every folder with code has its own README; [`docs/README.md`](docs/README.md) indexes them all.

| Path                                              | Contents                                                                                                                                                                                                    |
| ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`backend/`](backend/README.md)                   | The Django API: [`exams/`](backend/exams/README.md) (the application, split into areas), [`config/`](backend/config/README.md) (settings and tunable limits), [`mcp_server/`](backend/mcp_server/README.md) |
| [`frontend/`](frontend/README.md)                 | The React app in [`src/`](frontend/src/README.md) and the browser checks in [`uicheck/`](frontend/uicheck/README.md)                                                                                        |
| [`exporter/`](exporter/README.md)                 | The PDF worker                                                                                                                                                                                              |
| [`sync/`](sync/README.md)                         | The daily job that keeps this system and a second one (for example the Azure edition) in step: questions, exams, providers and areas                                                                              |
| [`ingest/`](ingest/README.md)                     | Upload location for new question packages and the one command that imports only what is new                                                                                                                 |
| [`deployment/local/`](deployment/local/README.md) | Self-hosted: Docker Compose, `.env.example`, a folder for backup archives                                                                                                                                   |
| [`docs/`](docs/README.md)                         | Architecture, design decisions, recovery runbook, README checker                                                                                                                                            |

## Engineering rules

- **Backend areas** depend on each other in one direction, enforced by `tests/architecture/test_layers.py`; see [`backend/exams/`](backend/exams/README.md).
- **Frontend layers** are `app` → `features` → `domain` → `shared`, and features never import each other; `src/architecture.test.js` enforces it.
- **Every tunable limit** (similarity thresholds, PDF windows, upload limits, timeouts, pagination) is in `backend/config/system.toml`; `CERTPREPPER_<SECTION>_<KEY>` overrides a value.
- **Style.** Python is formatted with `ruff`, JavaScript with Prettier, both at 120 columns; CSS uses design tokens, never raw colours.
- **Documentation.** `python3 docs/check_readmes.py` checks that every folder README lists exactly its files and that links resolve.

## Commands

Run these from `deployment/local/` (or add `-f deployment/local/docker-compose.yml`).

```bash
# run
docker compose up --build -d              # backend, import worker, MCP server, exporter, frontend (and postgres with the test database from .env.example)
docker compose exec backend python manage.py upload_packages /data --auto-approve --no-match

# test
docker compose up -d --wait postgres
docker compose run --rm --no-deps backend python manage.py test --parallel 4     # about a minute
docker compose run --rm --no-deps backend python manage.py test exams.tests.questions   # one area
docker compose exec frontend npm test                              # Vitest
docker compose exec exporter pytest -q                             # PDF worker
python3 docs/check_readmes.py                                      # READMEs match the folders (from the repository root)

# browser checks (from the repository root; the local deployment signs in with a password)
frontend/uicheck/run.sh editor            # or runner, mobile, review_flows ... see frontend/uicheck/README.md
```

Backend tests run against the compose PostgreSQL and give every test its own prefixed tables, so they can run in parallel.

## Configuration

Settings live in `deployment/local/.env` (copy `.env.example`):

| Variable                                                                                                        | Purpose                                                                                                                                                  |
| --------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_PASSWORD`                                                        | Admin account, created or updated on every start                                                                                                         |
| `TEST_USER_USERNAME`, `TEST_USER_PASSWORD`, `TEST_USER_ROLE`                                                    | Second account (role `user`, `maintainer` or `admin`)                                                                                                    |
| `PUBLIC_URL`                                                                                                    | Address of the site (default `http://localhost:5173`)                                                                                                    |
| `MODEL_PROVIDER`                                                                                                | `foundry` (default) or `openai` for any OpenAI-compatible server (OpenAI, OpenRouter, Ollama)                                                            |
| `MODEL_ENDPOINT`, `MODEL_API_KEY`                                                                               | The model server's address and key; empty `MODEL_ENDPOINT` turns every model feature off, `fake` is a test stand-in                                      |
| `MODEL_NAME`                                                                                                    | The chat model for every use (the PDF reader, answer lookup, assistants)                                                                                 |
| `MODEL_PDF_DEPLOYMENT`, `MODEL_ASSISTANT_DEPLOYMENT`                                                            | Optional: a different model for the PDF reader and for the assistants (answer lookup, question helper); empty uses `MODEL_NAME`                   |
| `MODEL_PDF_ENDPOINT`, `MODEL_PDF_API_KEY`, `MODEL_PDF_PROVIDER` (and the same with `ASSISTANT` or `EMBEDDINGS`) | Optional: a use gets its own server, key and provider (`foundry` or `openai`); what is empty uses `MODEL_ENDPOINT`, `MODEL_API_KEY` and `MODEL_PROVIDER` |
| `MODEL_EMBEDDINGS_DEPLOYMENT`                                                                                   | The embeddings model for duplicate detection                                                                                                             |
| `SIMILARITY_THRESHOLD`, `SIMILARITY_STRONG`                                                                     | Score from which a question counts as similar (0.85) or very likely a duplicate (0.93)                                                                   |

[`backend/config/README.md`](backend/config/README.md) lists every setting the backend reads.

## Sign-in and roles

`AUTH_MODE` chooses how people sign in: `basic` (default; username and password from `.env`, a signed cookie) or `authentik` (an OpenID Connect provider; see `OIDC_*` in the [local deployment](deployment/local/README.md)). `AUTH_PROVIDER` may name a dotted path to another provider. The first sign-in of an external identity registers the person as a plain user. The PDF worker uses a read-only service token (`EXPORT_SERVICE_TOKEN`). Everything except the health and auth-config endpoints needs a login.

## Backends and editions

The data and platform code sits behind neutral interfaces chosen by settings, each a short name or a dotted class or function path:

| Setting                | Default      | Chooses                         |
| ---------------------- | ------------ | ------------------------------- |
| `STORE_BACKEND`        | `postgres`   | Tables (`POSTGRES_DSN`)         |
| `BLOB_BACKEND`         | `filesystem` | Blobs (`BLOB_ROOT`)             |
| `QUEUE_BACKEND`        | `postgres`   | Queues                          |
| `AUTH_MODE`            | `basic`      | Sign-in: `basic` or `authentik` |
| `AUTH_PROVIDER`        | `local`      | Sign-in                         |
| `MODEL_TOKEN_PROVIDER` | empty        | Bearer token for model calls    |
| `MCP_IDENTITY`         | `local`      | Identity of the MCP server      |

The frontend picks an edition module at build time (`VITE_EDITION`, `frontend/src/shared/edition/`) for an external sign-in and analytics. A cloud edition for Azure (Terraform, Functions, Static Web Apps, hosted agents) is kept in the separate `Azure-CertPrepper` repository, which merges this one and plugs its own backends into the settings above.

## Data format

An exam package is a folder `exam_questions/<provider>/<exam>/` with `exam.json` in the public format (`certprepper-questions/v2`: an `exam` block, `areas`, `case_studies` and `questions`) and `images/`, referenced by relative links; `exam_questions/providers.json` names each provider and its levels. A ZIP of one package folder can be uploaded in the app, next to PDFs, which are the only two upload kinds. The format is specified in [`backend/exams/questions/schema/`](backend/exams/questions/schema/README.md); the loader and pipeline are in [`backend/exams/imports/`](backend/exams/imports/README.md).

Loading a package is an admin action: existing exams are skipped unless `--replace`, which deletes the exam's questions and loads the package fresh.

## Backup and restore

All tables (except import state and sign-in tokens) and all pictures are written to one Parquet archive per backup, so a lost installation can be rebuilt.

To use an archive in an installation, put it in `deployment/local/backups/` (see [`deployment/local/`](deployment/local/README.md)); an empty system restores it on start.

The recovery steps are in [`docs/runbook-recovery.md`](docs/runbook-recovery.md); the format is in [`backend/exams/backup/`](backend/exams/backup/README.md).

## License

MIT License, see [`LICENSE`](LICENSE). Created by Alexander Hilberer ([hilberer.dev](https://www.hilberer.dev)); copies keep the copyright notice.
