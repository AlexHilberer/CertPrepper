# Azure deployment

`deployment/azure/` holds the command, images and Terraform that put CertPrepper on Azure and run maintenance jobs against the deployed data.

## Purpose

- `deploy.sh` builds images in the registry, applies the Terraform, uploads the API and the frontend, creates the hosted agents and loads the question bank.
- The Dockerfiles define the images of the Container Apps jobs, the MCP app and the hosted agents.
- `terraform/` describes every Azure resource (see its [README](terraform/README.md)).

## Where it fits

One resource group holds everything. A Static Web App serves the frontend, signs people in with Entra ID and forwards `/api` to a Flex Consumption Function that runs the Django API. One storage account accepts only Entra identities: tables for data, blobs for images, uploads, PDFs and backups, queues for work. Queue-triggered Functions hand import and verify messages to Foundry hosted agents. Container Apps jobs build PDFs, run maintenance commands and write backups. With `MODEL_PROVIDER=external` (see below) there is no Foundry: queue-triggered jobs process the import and verify queues instead of hosted agents. The MCP server runs as a Container App.

```mermaid
flowchart LR
  user[Browser] --> swa[Static Web App]
  swa -->|"/api"| func["Function: Django API"]
  func --> st[("Storage account")]
  func --> ai["AI Foundry models"]
  func -->|"queue trigger"| agents["Hosted agents: import, verify"]
  agents --> st
  agents --> ai
  st -->|"export-requests queue"| pdf["PDF job: exporter image"]
  pdf -->|"API with service token"| swa
  weekly["Weekly PDF job"] -->|"queue rebuilds"| swa
  imp["Importer job and backup jobs"] --> st
  mcp["MCP app"] --> st
```

## Files

| File                  | What it does                                                                                                                                                                                                                                                                                                              |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `deploy.sh`           | The deployment command; loads `.env`, checks the `ENTRA_*` values, sets the `TF_VAR_*` variables and runs Terraform, `az`, npm and the Static Web Apps CLI.                                                                                                                                                               |
| `data.sh`             | Manage commands in the importer job (`run_manage_command`, `run_import_job`, `build_importer`) and the backup steps built on them: `snapshot`, `snapshot_before_change`, `restore_check`, `migrate_layout` (runs `index_users`), `bank_export` and the `BANK` choice (`deployment_is_fresh`, `bank_choice`, `load_bank`). |
| `lib.sh`              | Helpers sourced by `deploy.sh`: `acr_build` (queues a registry build and polls its status, so it never hangs on a log stream), `in_parallel`, `poll` and `page_has`.                                                                                                                                                      |
| `tests/`              | `test_lib.sh` and `test_data.sh`, which run the helpers against stub `az`, `curl`, `terraform`, `python3` and `sleep` commands (shared set-up in `stubs.sh`).                                                                                                                                                             |
| `exporter.Dockerfile` | PDF worker image: Python 3.12, TeX Live LuaLaTeX, pandoc, Inter and JetBrains Mono; runs `app.worker --once`.                                                                                                                                                                                                             |
| `agent.Dockerfile`    | Hosted agent image (`agents/import_agent/` or `agents/verify_agent/`, chosen by build argument `AGENT`): backend, `agents/common`, poppler and the pinned hosting packages; listens on port 8088.                                                                                                                         |
| `importer.Dockerfile` | The backend without the question banks; the image of the importer, backup and backup-request jobs and of every manage command run by `deploy.sh`.                                                                                                                                                                         |
| `mcp.Dockerfile`      | MCP server image: backend plus `requirements-mcp.txt`; runs `uvicorn mcp_server.asgi:application` on port 8001.                                                                                                                                                                                                           |
| `scripts/`            | `entra_redirect.sh`: adds or removes one redirect URI on the Entra app registration.                                                                                                                                                                                                                                      |
| `agents/`             | The hosted import and verify agents, each with its own README (see [`agents/common`](agents/common/README.md)).                                                                                                                                                                                                           |

## How it works

### Prerequisites

- `az login` with rights on the subscription, Terraform 1.6 or newer, Node (frontend build and Static Web Apps CLI), `zip` and `curl`. Images are built in the registry with `az acr build`, so local Docker is not needed.
- The Entra app registration is created by hand; `.env` (from `.env.example`) holds `ENTRA_TENANT_ID`, `ENTRA_BACKEND_CLIENT_ID` and `ENTRA_BACKEND_CLIENT_SECRET`. `deploy.sh` exits when one is missing. Terraform only appends the redirect URIs, through `scripts/entra_redirect.sh`, which reads the existing list, adds or removes one URI and turns on ID token issuance for the Static Web App sign-in.

### What Terraform does not create

| Item                                     | Created by                                                                        |
| ---------------------------------------- | --------------------------------------------------------------------------------- |
| Entra app registration                   | By hand                                                                           |
| Hosted agents and their role assignments | `deploy.sh agents`, through the Foundry REST API (api-version `v1`)               |
| Application code                         | Images built in the registry; API zip and frontend uploaded by `deploy.sh static` |
| Question bank                            | A backup restore or a package load (`BANK`)                                       |

### Order of `up`

`up` takes a snapshot first when an importer job exists (`SKIP_SNAPSHOT=1` skips it; a failed snapshot stops `up`), then runs the steps below.

```mermaid
flowchart TD
  a[terraform init] --> s["snapshot: backup and verify"]
  s --> b{registry in state?}
  b -->|no| c["terraform apply -target registry"]
  b -->|yes| d
  c --> d["az acr build in parallel: exporter, mcp, importer (not again after a snapshot)"]
  d --> f["terraform apply with the image tag"]
  f --> g[prune old image tags]
  g --> h["api: zip deploy, wait for build id"]
  h --> i["frontend: build, swa deploy, wait"]
  i --> j{BANK}
  j -->|"latest or stamp"| k["restore_data in the importer job"]
  j -->|"packages:dir"| l["upload_packages from this machine"]
  j -->|none| m[done]
```

### Subcommands

| Command                                                            | What it does                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `plan`, `apply`                                                    | `terraform plan` or `apply`; both need `IMAGE_TAG`, the tag already in the registry.                                                                                                                                                                                                                                                                                                                                          |
| `up`                                                               | The full infrastructure deployment above.                                                                                                                                                                                                                                                                                                                                                                                     |
| `api`                                                              | Zips `backend/` with a build id in `exams/build_info.py`, deploys it with a remote build and waits until `/api/health/` reports that build id; retries the upload up to three times.                                                                                                                                                                                                                                          |
| `frontend`                                                         | `npm ci`, build with the Application Insights connection string and the Previsionz logo by default (`CERTPREPPER_REMOTE_BRAND=generic` builds the generic one), tenant id written into `staticwebapp.config.json`, `swa deploy`, wait until the site and `/api/health/` answer.                                                                                                                                               |
| `static`                                                           | `api`, then `frontend`.                                                                                                                                                                                                                                                                                                                                                                                                       |
| `migrate`                                                          | Builds the importer image and runs `index_users` and `index_content_hashes`, which bring stored rows to the layout the code reads fastest (user names, the question hashes the PDF fingerprints read). Safe to repeat; `up` runs it last. After a release that adds a layout step, run `static` first (the code works on old rows) and `migrate` afterwards.                                                                  |
| `agents [import\|verify]`                                          | Needs Foundry (refuses with `MODEL_PROVIDER=external`). Builds the agent image, creates or updates the hosted agent (`certprepper-import`, `certprepper-verify`), grants its identity the three storage data roles and Cognitive Services OpenAI User, waits until the version is active and prints the `TF_VAR_<kind>_agent_url` value for the next apply. The deployer needs Foundry Project Manager (Terraform grants it). |
| `report`, `embed`, `similar`, `images`, `archive`, `resume-budget` | Run `report_exports`, `embed_questions`, `similar_report`, `convert_images`, `archive_pdfs` or `resume_budget_jobs` in the importer job; extra arguments go to the command.                                                                                                                                                                                                                                                   |
| `backup`, `restore`                                                | Run `backup_data` or `restore_data` in the importer job.                                                                                                                                                                                                                                                                                                                                                                      |
| `snapshot`                                                         | `backup_data`, then `restore_data --verify` (reads the newest backup completely, writes nothing).                                                                                                                                                                                                                                                                                                                             |
| `restore-check [stamp]`                                            | `restore_data --verify` for the newest or the named backup.                                                                                                                                                                                                                                                                                                                                                                   |
| `bank-export [dir] [args]`                                         | Runs `export_packages` on this machine (Python with `backend/requirements.txt` and the storage data roles); `dir` defaults to `exam_questions_backup`.                                                                                                                                                                                                                                                                        |
| `redeploy`                                                         | `up` with `BANK=latest` unless `BANK` is set; arguments go to `restore_data`.                                                                                                                                                                                                                                                                                                                                                 |
| `all`, `destroy`                                                   | `up` then print the site URL; `terraform destroy`.                                                                                                                                                                                                                                                                                                                                                                            |

### The question bank

`BANK` decides what happens to the data after the code is deployed; `up` prints the choice first.

| `BANK`                             | Effect                                                                                                                                                                                                                    |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `latest`                           | Restores the newest `certprepper-<stamp>.zip` of `backup_location` with `restore_data`, which refuses a system that holds data. Default for `redeploy` and for `up` on a fresh deployment (no importer job in the state). |
| `<stamp>`, e.g. `20261103T020000Z` | Restores that archive; fails when it does not exist.                                                                                                                                                                      |
| `packages:<dir>`                   | Runs `upload_packages <dir> --auto-approve --no-match --max-parallel 3` from this machine; the import agent processes the packages.                                                                                       |
| `none`                             | Leaves the data alone. Default for `up` on an existing deployment.                                                                                                                                                        |

### New subscription

The local Terraform state belongs to the subscription it was created in. For another subscription create a workspace and select the subscription with `az account set`:

```bash
terraform -chdir=deployment/azure/terraform workspace new <name>
TF_WORKSPACE=<name> deployment/azure/deploy.sh up
```

### Operating notes

- Manage commands run through `run_manage_command`: it reads the importer job's image and environment and starts the job with `--command sh --args run_manage.sh`, the command in `MANAGE_ARGS`. A start override needs `--image` and replaces the job's environment, so both are passed on; `backend/run_manage.sh` runs `python manage.py $MANAGE_ARGS`. The script waits up to two hours.
- The importer image is tagged `import` and rebuilt by each command that uses it. `prune_images` keeps the three newest exporter and MCP tags.
- `deploy.sh` removes the `AzureWebJobsStorage` app setting after `up`, `apply` and `api`: with shared keys off the Function uses the identity-based `AzureWebJobsStorage__*` settings, and a connection string would override them.
- On a brand-new Static Web App the health check in `api` cannot pass because the site has no content yet. The zip upload works; `deploy.sh frontend` then deploys the app and checks both.
- Static Web Apps limits an API request to 45 seconds, so uploads travel in pieces and commit, bulk and rebuild work is queued.
- Model quotas are per subscription and model. Check them with `az cognitiveservices usage list -l <region>` before an apply; `foundry.tf` asks for 1000K tokens a minute for the `pdf` deployment and 250K for `assistant`, and a larger request than the quota fails the apply.
- Flex Consumption keeps no deployment logs; Application Insights (created by Terraform) shows failures. Job logs are not in Log Analytics; read them with `az containerapp job logs show` while the job runs.
- Terraform state is local and contains secrets; copy `terraform.tfvars.example` to `terraform/terraform.tfvars` first. Storage accepts only Entra tokens, so a developer machine needs `az login` and a data role (Terraform grants the deployer the blob, queue and table roles).
- `scheduled_jobs = false` removes the weekly PDF job. It queues only missing, outdated and failed PDFs. The weekly backup job exists while `backup_enabled` is true, the weekly budget resume job while `budget_resume_enabled` is true.

## Interfaces

Usage: `deployment/azure/deploy.sh plan|up|apply|api|frontend|static|agents|report|embed|similar|images|archive|resume-budget|backup|restore|snapshot|restore-check|bank-export|redeploy|all|destroy`.

| Variable                                                                    | Meaning                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| --------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ENTRA_TENANT_ID`, `ENTRA_BACKEND_CLIENT_ID`, `ENTRA_BACKEND_CLIENT_SECRET` | Required in `.env`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `MODEL_PROVIDER`                                                            | `foundry` (default) or `external`. With `external`, `MODEL_ENDPOINT` (base URL of an OpenAI-compatible provider), `MODEL_NAME`, `MODEL_EMBEDDINGS_DEPLOYMENT` and `MODEL_API_KEY` are required; `deploy.sh` exports them as `TF_VAR_model_*`, no Foundry resources are created and the key goes to Key Vault. Each use can have its own: `MODEL_PDF_DEPLOYMENT` and `MODEL_ASSISTANT_DEPLOYMENT` (chat models, default `MODEL_NAME`), and `MODEL_PDF_ENDPOINT`, `MODEL_PDF_API_KEY` (likewise `ASSISTANT` and `EMBEDDINGS`), which fall back to `MODEL_ENDPOINT` and `MODEL_API_KEY`; own keys are Key Vault secrets `model-<use>-api-key`. Every use needs an endpoint and a key from one of the two places. The provider stays OpenAI-compatible. After switching, run `deploy.sh embed`, because vectors of another embeddings model are not comparable. |
| `ARM_SUBSCRIPTION_ID`                                                       | Defaults to the current `az` subscription.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `IMAGE_TAG`                                                                 | Image tag; a timestamp when unset, required for `plan` and `apply`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `AUTO_APPROVE`                                                              | `1` skips the Terraform confirmation.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `SKIP_SNAPSHOT`                                                             | `1` skips the snapshot before a change.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| `BANK`                                                                      | `latest`, a backup stamp, `packages:<dir>` or `none`.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `PYTHON`, `STORAGE_ACCOUNT_NAME`                                            | Interpreter and account for `bank-export` and `BANK=packages:`; the account defaults to the Terraform output.                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |

## Tests

Backups and recovery are in [`docs/runbook-recovery.md`](../../docs/runbook-recovery.md).

`bash deployment/azure/tests/test_lib.sh` and `bash deployment/azure/tests/test_data.sh` run without touching Azure. `deploy.sh api` and `deploy.sh frontend` check their own result against the live site; `deploy.sh plan` previews infrastructure changes.
