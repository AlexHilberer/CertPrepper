# CertPrepper

A certification exam trainer on Azure. Learners practise exams from curated question banks, take timed mock exams and download PDFs; maintainers keep the questions correct with the help of AI models. The system covers the full path from a PDF dump to a verified, searchable, exportable question.

![Start page](docs/images/home.png)

## Highlights

- **Three study modes per exam.** Continuous practice (five question types: multiple choice, dropdown, drag and drop, yes/no statements, custom; filters, shuffle, remembered answers), a timed mock exam (case study, scenario, pass mark, scoring per area, attempt history) and index cards (one question at a time, drawn by Leitner box so weak questions come back more often).
- **Your own tags and memory.** Tag any question and mark it as difficult; filter practice and index cards by your tags, the difficult mark or how well you know a question (New, Poor, Medium, Good); the exam always draws at random from all verified questions. A statistics page shows good, partial and wrong answers per mode and question, and every record can be deleted per question, per mode or all at once. Questions can be hidden for yourself only (admins see which ones people hide), the exam can favour poorly known and difficult questions, and exam and index cards can include unverified questions.
- **Bulk import from PDF or ZIP.** A multimodal model reads PDF exam dumps; every candidate is validated, compared with the exam's existing questions by meaning, reviewed by the uploader and added as unverified. See the [import pipeline](docs/architecture.md#import-pipeline).
- **Question quality.** Verified and unverified states, flags, retire and restore, side-by-side comparison with the previous version, and a verifier agent that checks questions against official documentation.
- **Assistants.** An MCP server lets Claude, ChatGPT or any MCP client practise one question at a time; an in-editor assistant turns a pasted picture or description into a question.
- **Offline PDFs** typeset with LaTeX: questions only, with solutions, or with explanations.
- **Operations.** One Parquet archive per backup with a weekly job and an admin button, restore into a fresh subscription, Terraform for the whole resource group.
- Dark and light themes, a mobile layout, Microsoft Entra sign-in.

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
    Browser["Browser<br/>React app"] --> SWA["Static Web App<br/>sign-in, hosting, /api proxy"]
    SWA -->|"identity header"| API["Function<br/>Django + DRF"]
    API --> Store[("Azure Storage<br/>tables, blobs, queues")]
    API --> Foundry["AI Foundry<br/>chat models, embeddings"]
    API -->|"queue messages"| Work["Hosted agents and<br/>Container Apps jobs"]
    Work --> Store
    Work --> Foundry
    Assistant["AI assistants"] --> MCP["MCP server"] --> Store
```

| Layer          | Technology                                                                                                                                                                                 |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Frontend       | React 18, Vite, plain JavaScript and CSS, Vitest, Playwright checks                                                                                                                        |
| API            | Python 3.12, Django 5 and Django REST Framework, JSON only                                                                                                                                 |
| Data           | Azure Table Storage (no relational database), Blob Storage, Storage Queues                                                                                                                 |
| Models         | Azure AI Foundry (two chat deployments and embeddings, hosted agents built with the Microsoft Agent Framework) or, with `MODEL_PROVIDER=external` on Azure, any OpenAI-compatible provider |
| Jobs           | Container Apps jobs triggered by queue messages, a LaTeX PDF worker (pandoc, LuaLaTeX)                                                                                                     |
| Infrastructure | Terraform, Static Web Apps, Flex Consumption Functions, managed identities, Key Vault                                                                                                      |

More diagrams (data model, sign-in, backup, deployment) are on the [architecture page](docs/architecture.md); the reasons behind the choices are in [design decisions](docs/design-decisions.md).

## Quick start

There are two ways to run CertPrepper: on your own machine with Docker (self-hosted, below) or in Azure ([Deployment to Azure](#deployment-to-azure)). The code is the same; only the folder [`deployment/local/`](deployment/local/README.md) or [`deployment/azure/`](deployment/azure/README.md) differs.

You need Docker.

```bash
cd deployment/local
cp .env.example .env          # set the passwords, optionally the model
docker compose up --build -d
```

The first start creates the storage and the accounts from `.env`, restores the newest backup archive from `deployment/local/backups/` when there is one (otherwise it queues every package in `exam_questions/` as an import job).

| What                       | Where                      |
| -------------------------- | -------------------------- |
| App                        | http://localhost:5173      |
| API                        | http://localhost:8000/api/ |
| MCP server                 | http://localhost:8001/mcp  |
| Storage emulator (Azurite) | ports 10000 and 10002      |

Sign in with the `DJANGO_SUPERUSER_*` (admin) or `TEST_USER_*` account from `.env`; no Microsoft account is needed.

Locally Docker Compose runs the same code as Azure: Azurite instead of Azure Storage, a password login instead of Static Web Apps, and one container per worker. AI features stay off until `MODEL_ENDPOINT` is set; see [Configuration](#configuration).

## Repository map

Every folder with code has its own README; [`docs/README.md`](docs/README.md) indexes them all.

| Path                                              | Contents                                                                                                                                                                                                    |
| ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`backend/`](backend/README.md)                   | The Django API: [`exams/`](backend/exams/README.md) (the application, split into areas), [`config/`](backend/config/README.md) (settings and tunable limits), [`mcp_server/`](backend/mcp_server/README.md) |
| [`frontend/`](frontend/README.md)                 | The React app in [`src/`](frontend/src/README.md) and the browser checks in [`uicheck/`](frontend/uicheck/README.md)                                                                                        |
| [`exporter/`](exporter/README.md)                 | The PDF worker                                                                                                                                                                                              |
| [`deployment/local/`](deployment/local/README.md) | Self-hosted: Docker Compose with Azurite, `.env.example`, a folder for backup archives                                                                                                                      |
| [`deployment/azure/`](deployment/azure/README.md) | `deploy.sh`, the Dockerfiles, [Terraform](deployment/azure/terraform/README.md) and the hosted [agents](deployment/azure/agents/common/README.md)                                                           |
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
docker compose up --build -d              # azurite, backend, exporter, frontend, import worker, MCP server
docker compose exec backend python manage.py upload_packages /data --auto-approve --no-match

# test
docker compose up -d azurite
docker compose exec backend python manage.py test --parallel 4     # about a minute
docker compose exec backend python manage.py test exams.tests.questions   # one area
docker compose exec frontend npm test                              # Vitest
docker compose exec exporter pytest -q                             # PDF worker
python3 docs/check_readmes.py                                      # READMEs match the folders (from the repository root)

# browser checks (from the repository root; the local deployment signs in with a password)
frontend/uicheck/run.sh editor            # or runner, mobile, review_flows ... see frontend/uicheck/README.md
```

Backend tests run against Azurite and give every test its own prefixed tables, so they can run in parallel.

## Configuration

The two deployments need different settings.

**Local** (`deployment/local/.env`, copy `.env.example`):

| Variable                                                                                                        | Purpose                                                                                                                                                  |
| --------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_PASSWORD`                                                        | Admin account, created or updated on every start                                                                                                         |
| `TEST_USER_USERNAME`, `TEST_USER_PASSWORD`, `TEST_USER_ROLE`                                                    | Second account (role `user`, `maintainer` or `admin`)                                                                                                    |
| `PUBLIC_URL`                                                                                                    | Address of the site (default `http://localhost:5173`)                                                                                                    |
| `STORAGE_CONNECTION_STRING`                                                                                     | Empty uses Azurite from the compose file                                                                                                                 |
| `MODEL_PROVIDER`                                                                                                | `foundry` (default) or `openai` for any OpenAI-compatible server (OpenAI, OpenRouter, Ollama)                                                            |
| `MODEL_ENDPOINT`, `MODEL_API_KEY`                                                                               | The model server's address and key; empty `MODEL_ENDPOINT` turns every model feature off, `fake` is a test stand-in                                      |
| `MODEL_NAME`                                                                                                    | The chat model for every use (the PDF reader, answer lookup, assistants)                                                                                 |
| `MODEL_PDF_DEPLOYMENT`, `MODEL_ASSISTANT_DEPLOYMENT`                                                            | Optional: a different model for the PDF reader and for the assistants (answer lookup, voice, question helper); empty uses `MODEL_NAME`                   |
| `MODEL_PDF_ENDPOINT`, `MODEL_PDF_API_KEY`, `MODEL_PDF_PROVIDER` (and the same with `ASSISTANT` or `EMBEDDINGS`) | Optional: a use gets its own server, key and provider (`foundry` or `openai`); what is empty uses `MODEL_ENDPOINT`, `MODEL_API_KEY` and `MODEL_PROVIDER` |
| `MODEL_EMBEDDINGS_DEPLOYMENT`                                                                                   | The embeddings model for duplicate detection                                                                                                             |
| `SIMILARITY_THRESHOLD`, `SIMILARITY_STRONG`                                                                     | Score from which a question counts as similar (0.85) or very likely a duplicate (0.93)                                                                   |

**Azure** (`deployment/azure/.env`, copy `.env.example`): `ENTRA_TENANT_ID`, `ENTRA_BACKEND_CLIENT_ID` and `ENTRA_BACKEND_CLIENT_SECRET` of the app registration, optionally `ENTRA_ADMIN_EMAILS`. Everything else is set by Terraform.

[`backend/config/README.md`](backend/config/README.md) lists every setting the backend reads.

## Sign-in and roles

`AUTH_MODE` chooses how people sign in: `local` (username and password from `.env`, a signed cookie) or `azure` (the Static Web App signs people in with Microsoft Entra and passes their identity in a header; the first sign-in registers them as a plain user). Terraform sets `azure`; the compose file sets `local`. The PDF workers use a read-only service token. Everything except the health and auth-config endpoints needs a login.

## Data format

An exam package is a folder `exam_questions/<provider>/<exam>/` with `exam.json` in the public format (`certprepper-questions/v2`: an `exam` block, `areas`, `case_studies` and `questions`) and `images/`, referenced by relative links; `exam_questions/providers.json` names each provider and its levels. A ZIP of one package folder can be uploaded in the app, next to PDFs, which are the only two upload kinds. The format is specified in [`backend/exams/questions/schema/`](backend/exams/questions/schema/README.md); the loader and pipeline are in [`backend/exams/imports/`](backend/exams/imports/README.md).

Loading a package is an admin action: existing exams are skipped unless `--replace`, which deletes the exam's questions and loads the package fresh.

## Deployment to Azure

`deployment/azure/deploy.sh` builds and ships everything; Terraform in `deployment/azure/terraform` describes one resource group: a Static Web App in front of a Flex Consumption Function running Django, a storage account only Entra identities can use, Container Apps jobs and apps, a container registry, Key Vault, Application Insights, an AI Foundry account with its model deployments (or, with `MODEL_PROVIDER=external` in `deployment/azure/.env`, an external OpenAI-compatible provider and queue-triggered jobs instead of Foundry), and the role assignments for every identity.

```bash
az login
deployment/azure/deploy.sh up          # first deployment: registry, images, infrastructure, site, bank restore
deployment/azure/deploy.sh static      # API and frontend only
deployment/azure/deploy.sh agents      # the hosted import and verify agents
```

It needs `az`, Terraform, Docker, Node and the `ENTRA_*` values in `deployment/azure/.env` (the Entra app registration is created once by hand). Another subscription is a Terraform workspace. Every command and variable is in [`deployment/azure/README.md`](deployment/azure/README.md).

## Backup and restore

All tables (except import state and sign-in tokens) and all pictures are written to one Parquet archive per backup, so a lost deployment can be rebuilt.

```bash
deployment/azure/deploy.sh backup                       # write a backup now (a weekly job does it too)
deployment/azure/deploy.sh restore                      # read the latest backup into the current, empty system
deployment/azure/deploy.sh redeploy                     # clean new instance: up + restore
```

To use an archive in a self-hosted installation, download it and put it in `deployment/local/backups/` (see [`deployment/local/`](deployment/local/README.md)); an empty system restores it on start.

`snapshot`, `restore-check` and `bank-export` are described in [`docs/runbook-recovery.md`](docs/runbook-recovery.md), which also holds what a backup holds and the step-by-step recovery; `up` snapshots first ([`deployment/azure/README.md`](deployment/azure/README.md)); the format is in [`backend/exams/backup/`](backend/exams/backup/README.md).

## License

MIT License, see [`LICENSE`](LICENSE). Created by Alexander Hilberer ([hilberer.dev](https://www.hilberer.dev)); copies keep the copyright notice.
