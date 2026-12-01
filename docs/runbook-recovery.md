# Runbook: backups and recovery

This runbook explains how CertPrepper's data is backed up, how to check a backup and how to bring a new instance back. Run commands from the repository root; `deployment/azure/deploy.sh` needs `az login` and `.env` (see the [deploy README](../deployment/azure/README.md)).

## Decision flow

```mermaid
flowchart TD
  start["Data lost or instance needed"] --> q1{"Backup archive available?"}
  q1 -->|yes| q2{"Whole system or one exam?"}
  q1 -->|no| q3{"Bank packages available?"}
  q2 -->|whole system| r1["Section 1: up with BANK=latest or a stamp"]
  q2 -->|one exam| r3["Section 3: upload_packages --replace"]
  q3 -->|yes| r2["Section 2: BANK=packages:dir"]
  q3 -->|no| r4["Upload the exam dumps again"]
  r1 --> after["Section 4: recreate what a backup does not hold"]
  r2 --> after
```

## What is backed up

| Kind | Content | Made by | Use |
|---|---|---|---|
| Backup archive | One zip `certprepper-<UTC stamp>.zip`: `manifest.json` (row counts, image list), `tables/<name>.parquet` for every table except `imports`, `importitems`, `exports`, `backuprequests` and the four `mcp*` tables, and `images/<container>/<name>` for the pictures of `media` and `uploads` | `backup_data`: weekly job, the admin Back up now button, `deploy.sh backup`, `deploy.sh snapshot` | Restoring everything into an empty system |
| Bank packages | The question bank only, as v2 packages (`<provider>/<exam>/exam.json`, `images/`, `providers.json`), deterministic | `export_packages` (`deploy.sh bank-export`) | Loading the bank into any instance, or one exam, through the normal import path |

The archive format is in [`backend/exams/backup/README.md`](../backend/exams/backup/README.md). Every archive is complete in itself; "the latest backup" is the newest `certprepper-*.zip` in the container listing.

## Where backups live

- Container `backups` of the app's storage account, or of the other account when `backup_storage_account_id` is set or `create_backup_account = true` (a separate GRS account with shared keys off, versioning and 30-day soft delete). The Terraform output `backup_location` names it. A backup in the main account is lost with the resource group, so use the separate account to survive that.
- The weekly job (`backup_enabled`, Saturdays 03:00 UTC) keeps the newest 8 archives (`[backup] keep` in `system.toml`); archives from `deploy.sh up` and `snapshot` count towards the 8.
- The admin Backups tab lists, downloads and deletes archives. Back up now queues a request on `backup-requests`, handled by the job `job-certprepper-bkreq-<suffix>`; the archive lands in the same container.
- A lifecycle rule moves archives to Cool after 30 days, to Archive after 90 and deletes them after 365 (`backup_cool_after_days`, `backup_archive_after_days`, `backup_delete_after_days`; `0` disables a step; see the [Terraform README](../deployment/azure/terraform/README.md)). Deleting an archive is safe: nothing points to it. Deleted blobs are recoverable for 14 days in the main account and 30 days in the separate account.
- Bank packages are written by `bank-export` to `exam_questions_backup/` on the machine that runs it; store them yourself.

## Inspecting and checking a backup

```bash
az storage blob list --auth-mode login --account-name <account> --container-name backups --prefix certprepper- -o table
deployment/azure/deploy.sh restore-check              # newest backup
deployment/azure/deploy.sh restore-check 20261103T020000Z
deployment/azure/deploy.sh snapshot                   # back up now, then verify that backup
```

- To read a table without restoring, download and unzip the blob, then `duckdb -c "select * from 'tables/questions.parquet' limit 10"`. Embedding vectors are bytes; a column of mixed values is JSON text.
- `restore_data --verify` reads every table file and image completely, writes nothing and exits non-zero on any problem. A failing check means the backup cannot be trusted: fix the cause and run `snapshot` again.
- `deploy.sh up` snapshots first: see the [deploy README](../deployment/azure/README.md).

### Archive tier

An archive in the Archive tier cannot be downloaded or restored until it is rehydrated, which takes up to about 15 hours at standard priority. Hot, Cool and Cold blobs are read directly.

```bash
az storage blob set-tier --auth-mode login --account-name <account> --container-name backups --name certprepper-<stamp>.zip --tier Hot
az storage blob show --auth-mode login --account-name <account> --container-name backups --name certprepper-<stamp>.zip --query properties.blobTier
```

## Recovery

`deploy.sh redeploy`, and `deploy.sh up` on a fresh deployment, restore a backup after the code is deployed and print the choice first. `BANK` changes it:

| `BANK` | Effect |
|---|---|
| `latest` | The newest archive in `backup_location`; skipped with a message when none exists. Default for `redeploy` and for `up` on a fresh deployment |
| `<stamp>` | `certprepper-<stamp>.zip`, such as `20261103T020000Z`; fails when it does not exist |
| `packages:<dir>` | Loads the bank packages in `<dir>` from your machine (section 2) |
| `none` | No bank; default for `up` on an existing deployment, which keeps its data |

The restore never overwrites: a system that holds data refuses unless `restore_data --overwrite` is passed. A named stamp can be restored by hand with `deploy.sh restore --backup <stamp>`.

### 1. A new instance after total loss

1. Locate the archives. They survive only in a separate backup account or a copy; find the account (`create_backup_account` or `backup_storage_account_id`).
2. Create new state: `terraform -chdir=deployment/azure/terraform workspace new <name>`, copy `terraform.tfvars` and set `backup_storage_account_id` to the backup account's id. Use a new `resource_group_name` if the old group still exists. A new subscription needs its own model quota (see the deploy README).
3. Create the Entra app registration if needed and fill `ENTRA_*` in `.env`.
4. `TF_WORKSPACE=<name> deployment/azure/deploy.sh up`. The apply takes 15 to 25 minutes, then the newest backup is restored (the snapshot is skipped on a first deployment). `restore_data` fails when a row count differs from the manifest.
5. Deploy the agents: `deploy.sh agents`, set `TF_VAR_import_agent_url` and `TF_VAR_verify_agent_url`, then `deploy.sh apply` with `IMAGE_TAG`.
6. Smoke test: open the site, sign in, check that `/api/health/` answers `"status":"ok"`, open an exam with pictures, answer a question and compare the exam and question counts with the manifest (`deploy.sh report`, Admin statistics).

A scratch workspace with `scheduled_jobs = false` is a safe place to rehearse; destroy it afterwards.

### 2. The bank only, from packages

1. `deploy.sh up`; the deployer holds the blob, queue and table data roles.
2. `export STORAGE_ACCOUNT_NAME=<account>`, then `cd backend && python manage.py upload_packages ../exam_questions_backup --no-match --auto-approve --max-parallel 3`.
3. The import agent processes one job per package; watch the jobs in the app. Then `deploy.sh embed` fills in the duplicate-search vectors.

A package load calls the models for pictures, the completeness check and the area stage, so it is bound by the Foundry quota. A backup restore needs no model calls and is the faster path when an archive exists.

### 3. One exam

```bash
cd backend && STORAGE_ACCOUNT_NAME=<account> python manage.py upload_packages ../exam_questions_backup --exam <slug> --replace --auto-approve --no-match
```

`--replace` deletes the exam's questions and loads the package again, so progress and flags on deleted questions are lost. Run `deploy.sh bank-export <dir> --exam <slug>` and `deploy.sh snapshot` first if the current state matters. A backup restore always covers the whole system.

### 4. What a backup does not hold

| Missing | How it is recreated |
|---|---|
| Import jobs and items | Upload the dump or package again |
| PDF exports | Rebuilt on request or by the weekly job; `backup_data --include-exports` can save them |
| MCP OAuth tables | Clients and tokens are reissued when an assistant connects again |
| Foundry deployments and project | Terraform (`foundry.tf`); check the quota |
| Hosted agents | `deploy.sh agents`, then the agent URLs into `terraform.tfvars` |
| Entra app registration | Created by hand; Terraform appends the redirect URIs |
| Key Vault secrets | Terraform; the Entra client secret comes from `.env` |
| Queues | Terraform creates them empty; unprocessed messages are lost |
| Roles of agents and users | Terraform and `deploy.sh agents` grant the service roles; user roles are in the `users` table |
