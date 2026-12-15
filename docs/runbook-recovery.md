# Runbook: backups and recovery

This runbook explains how CertPrepper's data is backed up, how to check a backup and how to bring a fresh installation back. Run commands from `deployment/local/`; `docker compose exec backend` runs them in the backend container. Operations that belong to a cloud edition (resource groups, storage lifecycle, hosted agents) are described in the `certprepper-azure` repository.

## Decision flow

```mermaid
flowchart TD
  start["Data lost or new installation needed"] --> q1{"Backup archive available?"}
  q1 -->|yes| q2{"Whole system or one exam?"}
  q1 -->|no| q3{"Bank packages available?"}
  q2 -->|whole system| r1["Section 1: restore the archive"]
  q2 -->|one exam| r3["Section 3: upload_packages --replace"]
  q3 -->|yes| r2["Section 2: load the packages"]
  q3 -->|no| r4["Upload the PDFs or packages again"]
  r1 --> after["Section 4: recreate what a backup does not hold"]
  r2 --> after
```

## What is backed up

| Kind           | Content                                                                                                                                                                                                                                                                                     | Made by                                        | Use                                                                                 |
| -------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------- | ----------------------------------------------------------------------------------- |
| Backup archive | One zip `certprepper-<UTC stamp>.zip`: `manifest.json` (row counts, image list), `tables/<name>.parquet` for every table except `imports`, `importitems`, `exports`, `backuprequests` and the four `mcp*` tables, and `images/<container>/<name>` for the pictures of `media` and `uploads` | `backup_data`, or the admin Back up now button | Restoring everything into an empty system                                           |
| Bank packages  | The question bank only, as v2 packages (`<provider>/<exam>/exam.json`, `images/`, `providers.json`), deterministic                                                                                                                                                                          | `export_packages`                              | Loading the bank into any installation, or one exam, through the normal import path |

The archive format is in [`backend/exams/backup/README.md`](../backend/exams/backup/README.md). Every archive is complete in itself; "the latest backup" is the newest `certprepper-*.zip` in the `backups` container.

## Where backups live

- The `backups` container of the blob store: the folder `/blobs/backups` in the `blobs` volume (`certprepper_blobs`). `docker compose down -v` deletes it with the rest, so copy archives out.
- `backup_data` keeps the newest 8 archives (`[backup] keep` in `system.toml`, or `--keep N`). Schedule it with the host's cron, for example `docker compose -f <path>/deployment/local/docker-compose.yml exec -T backend python manage.py backup_data`.
- The admin Backups tab lists, downloads and deletes archives. Back up now queues a request on `backup-requests`; the compose stack runs no worker for it, so start `python manage.py run_backup_request --forever` in the backend container to serve it.
- Bank packages are written by `export_packages <folder>` into a folder you choose; store them yourself.

## Inspecting and checking a backup

```bash
docker compose exec backend python manage.py backup_data
docker compose exec backend python manage.py restore_data --verify                    # newest backup
docker compose exec backend python manage.py restore_data --verify --backup 20261103T020000Z
```

- To read a table without restoring, download and unzip the archive, then `duckdb -c "select * from 'tables/questions.parquet' limit 10"`. Embedding vectors are bytes; a column of mixed values is JSON text.
- `restore_data --verify` reads every table file and image completely, writes nothing and exits non-zero on any problem. A failing check means the backup cannot be trusted: fix the cause and run `backup_data` again.

## Recovery

An empty system restores an archive in one of two ways: put `certprepper-<stamp>.zip` in `deployment/local/backups/` before the first start (the newest one is restored without the embeddings), or restore by hand.

```bash
docker compose exec backend python manage.py restore_data --backup <stamp>                  # in the blob store
docker compose exec backend python manage.py restore_data --file /backups/certprepper-<stamp>.zip   # a file from backups/
```

`--skip-tables <name>` leaves a table out. The restore never overwrites: a system that holds data refuses unless `--overwrite` is passed. It stops with "the backup is damaged" when a row count differs from the manifest.

### 1. A new installation after total loss

1. Copy the archive you kept into `deployment/local/backups/`.
2. `cp .env.example .env`, set the passwords and the model, then `docker compose up --build -d`. The backend restores the archive on the first start.
3. If a model is configured, rebuild the duplicate-search vectors: `docker compose exec backend python manage.py embed_questions`.
4. Smoke test: open http://localhost:5173, sign in, check that `/api/health/` answers `"status":"ok"`, open an exam with pictures, answer a question and compare the exam and question counts with the manifest (Admin statistics).

### 2. The bank only, from packages

1. Start the stack without a backup in `backups/` (the first start loads `exam_questions/` the same way).
2. `docker compose exec backend python manage.py upload_packages /data --no-match --auto-approve --max-parallel 3` for packages in `exam_questions/`; mount another folder to load packages from elsewhere.
3. The import worker processes one job per package; watch the jobs in the app. Then `embed_questions` fills in the duplicate-search vectors.

A package load calls the models for pictures, the completeness check and the area stage, so it is bound by the model's rate limits. A backup restore needs no model calls and is the faster path when an archive exists.

### 3. One exam

```bash
docker compose exec backend python manage.py upload_packages /data --exam <slug> --replace --auto-approve --no-match
```

`--replace` deletes the exam's questions and loads the package again, so progress and flags on deleted questions are lost. Run `export_packages <folder> --exam <slug>` and `backup_data` first if the current state matters. A backup restore always covers the whole system.

### 4. What a backup does not hold

| Missing               | How it is recreated                                                                  |
| --------------------- | ------------------------------------------------------------------------------------ |
| Import jobs and items | Upload the PDF or package again                                                      |
| PDF exports           | Rebuilt on request or by `app.weekly`; `backup_data --include-exports` can save them |
| MCP OAuth tables      | Clients and tokens are reissued when an assistant connects again                     |
| Queues                | Created empty by `ensure_storage`; unprocessed messages are lost                     |
| Accounts from `.env`  | `ensure_users` recreates them on every start                                         |
| Roles of other users  | In the `users` table, so the backup holds them                                       |
