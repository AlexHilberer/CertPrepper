# Backup

## Purpose

Backs up all of the app's data into one zip archive per backup and restores it into a fresh system: the Table Storage tables as Parquet files, the pictures as they are, and a manifest that lets a restore verify what it read. The management commands `backup_data` and `restore_data` drive it (plus `export_packages`, a readable copy of the question bank only; see [../management/README.md](../management/README.md)). In Azure a weekly Container Apps job runs the backup, and `deployment/azure/deploy.sh backup`, `restore` and `redeploy` run them by hand.

## Where it fits

Tooling on top of the layers, like `management/` and `tests/`. It imports only `store` (`clients`: the cached table, container and queue clients) and `config.system_config`. Only `admin_api/backups.py` imports it from the app (listing, delete and download use `archives.py` and `layout.py` only). `pyarrow` (`requirements-backup.txt`, not in the Function's `requirements.txt`) is imported lazily inside `tables.py`, so the API process never loads it.

## Files

| File | What it does |
|------|--------------|
| `layout.py` | What a backup holds (which tables and containers), the format name, the stamp format and archive names (`archive_name`, `stamp_of`), the tagged JSON encoding of values (bytes, int64, datetimes), `scratch_file` (a temporary path). |
| `archives.py` | Finding archives: `list_archives` (blobs matching the name pattern with metadata, newest first). The listing is the only index. |
| `tables.py` | One table as one Parquet file: `write_file` (two passes over the table query, row groups of 5,000 rows) and `read_file` (row count of the metadata plus a generator, one row group at a time). |
| `target.py` | `backup_container`: the `backups` container (a `Blobs`) of this storage account. |
| `export.py` | `backup`: builds the zip in a temporary file (tables, images streamed blob to member, manifest), uploads it once complete with metadata, prunes old archives by listing; returns the stamp. |
| `restore.py` | `restore`: downloads the archive and reads it into this system, refusing a non-empty one without `overwrite` and checking row counts; `verify`: reads the archive completely and writes nothing. |
| `packages.py` | `export_packages`: the inverse of `upload_packages`; writes the question bank as `providers.json` plus `<provider>/<exam>/exam.json` (v2) and `images/`; `zip_folder`. |

## How it works

```mermaid
flowchart LR
    admin["Admin page: Back up now"] --> req[("backuprequests: queued")]
    admin --> q[["backup-requests queue"]]
    sched["Weekly Container Apps job"] --> exp
    q --> worker["run_backup_request --once"]
    worker --> exp["export.backup"]
    exp --> zip[("backups container: certprepper-stamp.zip")]
    zip --> rest["restore.restore"]
    zip --> ver["restore.verify, read only"]
    rest --> sys[("Tables and images of a system")]
```

**Layout.** A backup is one blob `certprepper-<stamp>.zip` (stamp UTC, `20261103T020000Z`) at the root of the `backups` container. Nothing else is a backup: other blob names are ignored, and there is no pointer or index file ("the latest" is the newest archive in the listing). The zip holds:

- `manifest.json`: `{format: "certprepper-backup/v2", stamp, includes_exports, tables: {name: {rows, bytes, tagged_columns}}, images: {container: [{name, size}]}}` (`bytes` of a table is the size of its Parquet file).
- `tables/<name>.parquet`: one file per table, zstd compressed, stored (not deflated) in the zip. One typed column per property, the union over the table (`PartitionKey`, `RowKey`, then sorted): str, bool, int32, int64 (restored as a Table Storage Int64), float64, bytes (binary column, so the embedding vectors are not base64), datetime (microsecond, UTC-aware or naive, one Arrow type each). Missing and None are null. A column whose values have mixed types becomes a string column of tagged JSON (`{"$b": base64}`, `{"$d": iso}`, `{"$i64": n}`) and is listed in `tagged_columns` and in the file's schema metadata (`certprepper`); restore reads it from the file. An empty table is a file with the schema and no rows.
- `images/<container>/<name>`: the pictures as they are.

The blob carries metadata `rows`, `tables` (count), `images` (count), `bytes` (uncompressed total), `includes_exports` (`1`/`0`) and `format`, so the admin page lists backups without opening any.

Open a table without restoring: unzip the archive, then `duckdb.sql("select * from 'tables/questions.parquet'")` or `pandas.read_parquet("tables/questions.parquet")` (vectors come as bytes; a tagged column is JSON text).

**What is in it.** Every table except `imports`, `importitems`, `exports` and the four `mcp*` OAuth tables (working data and tokens that can be rebuilt or reissued), and the images of the `media` and `uploads` containers. `--include-exports` also saves the `exports` table and the PDFs (they can be rebuilt, so they are off by default). Queues are not saved.

**Backup.** `export.backup(target, keep, include_exports)` writes a full zip in a temporary file (no whole archive in memory, no de-duplication between backups), uploads it in one call only when complete, then deletes the oldest archives beyond `keep` (default 8 from `[backup] keep` in `system.toml`), found by listing. The target is this account's `backups` container, created by `create_storage`. `run_backup_request` prunes after the upload (`keep=0` in `export.backup`), so a prune failure only logs and the request stays `done`; a crash marks it `failed` and a stale queue pop receipt is logged.

**Restore.** `restore.restore(source, backup, overwrite)` picks the newest archive (`latest`) or the named stamp ("There is no backup" / "Backup <stamp> does not exist"), downloads it to a temporary file, checks the manifest format, creates missing tables and containers, then refuses unless the system is empty (no row in the `exams` table) or `overwrite` is set. Each table is upserted in transactions per partition (at most 100 rows or about 3 MB), read by row group, and its row count must equal the manifest's, else the restore stops with "the backup is damaged". Then every image is uploaded. A restore does not delete anything that is not in the backup.

**Verify.** `restore.verify(source, backup)` reads the whole archive: every Parquet file (all row groups, every tagged value parsed) with its row count compared to the manifest and to the Parquet metadata, every manifest image present, readable (zip checksum) and of the listed size. It writes nothing and returns the list of problems (the command exits non-zero when it is not empty).

**Package export.** `export_packages.export_packages(root, exams, ...)` writes, per exam with at least one question to write, `<provider slug>/<exam slug>/exam.json` in format v2 (exam block, areas in position order, the case studies and scenarios the questions use, questions in number order via `from_internal`) and `images/<sha1 of content, 20 hex>.<ext>` for every `/api/media/` or `/api/uploads/` picture in questions and case studies (links rewritten to `images/...`, identical pictures stored once). Each question carries `source_number` (its number, which `upload_packages` keeps for a new or replaced exam), its area name, `case_study`, `retired: true` and `notes`. Deleted questions are never written; retired ones only with `--include-retired`; unverified ones are written by default with a note "Unverified in the source system." (a load into another system makes everything Verified, so the note is the only trace), left out with `--only-verified`. Output is deterministic (no timestamps, fixed key and file order), so it diffs cleanly in git; an exam's folder is replaced on each run, other exams' folders are untouched, and a filtered run merges into an existing `providers.json`. `--zip` writes `<folder>.zip` with sorted names and fixed timestamps.

## Interfaces

- `python manage.py backup_data [--keep N] [--include-exports]`
- `python manage.py restore_data [--backup STAMP] [--file ZIP] [--skip-tables T...] [--overwrite]` (STAMP defaults to the newest archive; `--skip-tables` leaves tables out; `--file` first copies a downloaded `certprepper-<stamp>.zip` into the container and restores that stamp)
- `python manage.py restore_data --verify [--backup STAMP]`: read-only check of a backup.
- `python manage.py export_packages <folder> [--exam SLUG ...] [--provider SLUG] [--zip] [--only-verified] [--include-retired]`; load back with `upload_packages <folder> --auto-approve [--no-match]`.
- `python manage.py run_backup_request [--once] [--forever]`: the worker for backups asked for in the admin page (queue `backup-requests`, records in table `backuprequests`, both set up by `store`; the table is never backed up). It sets a record running, calls `export.backup` with the same target and `keep` as `backup_data`, then done (with the stamp; the admin page shows `archive_missing` when that archive was deleted later) or failed (generic text, detail in the log). A finished record is not run again, a message without a record is dropped, a message handed out more than `[backup] request_max_attempts` times fails its record.
- Settings: `BACKUP_SCHEDULE_TEXT` (only shown in the admin page), `[backup] keep, request_stale_seconds, request_visibility_seconds, request_max_attempts`.
- Azure: an event-triggered job runs `run_backup_request --once` when `backup-requests` has a message; the job `job-certprepper-backup` (schedule `backup_schedule` in `deployment/azure/terraform`); `deploy.sh backup`, `restore`, `redeploy` (= `up` followed by a restore).

## Tests

`backend/exams/tests/tooling/` (needs Azurite; `test_export_packages.py` holds the round trip through `upload_packages`). Run `docker compose exec backend python manage.py test exams.tests.tooling`.

**Limits.** A table that does not exist yet (a new one before `terraform apply`) is backed up as an empty table. A restore into a system that already has data needs `--overwrite`; a restore into a fresh system is the intended use. Package export carries no provider logos or website, flags, verifier checks or history (use `backup_data` for those); `source_url` is exported only for questions that have one; only Markdown `![..](/api/...)` pictures are carried, an `<img>` inside case study HTML keeps its stored link, and a link whose blob is missing stays as it is with a warning.

## Interfaces

- `python manage.py backup_data [--keep N] [--include-exports]`
- `python manage.py restore_data [--backup STAMP] [--file ZIP] [--overwrite]` (STAMP defaults to the newest archive); `restore_data --verify` is the read-only check of a backup.
- `python manage.py export_packages <folder> [--exam SLUG ...] [--provider SLUG] [--zip] [--only-verified] [--include-retired]`; load back with `upload_packages <folder> --auto-approve [--no-match]`.
- `python manage.py run_backup_request [--once] [--forever]`: the worker for backups asked for in the admin page (queue `backup-requests`, records in table `backuprequests`, both set up by `store`; the table is not backed up). It sets a record running, calls `export.backup` with the same target and `keep` as `backup_data`, then marks it done (with the stamp; the admin page shows `archive_missing` when that archive was deleted later) or failed (generic text, detail in the log). A finished record is not run again, a message without a record is dropped, and a message handed out more than `[backup] request_max_attempts` times fails its record.
- Settings: `BACKUP_SCHEDULE_TEXT` (only shown in the admin page), `[backup] keep, request_stale_seconds, request_visibility_seconds, request_max_attempts`.
- Azure: an event-triggered job runs `run_backup_request --once` when `backup-requests` has a message; the scheduled job `job-certprepper-backup` (schedule `backup_schedule` in `deployment/azure/terraform`); `deploy.sh backup`, `restore`, `redeploy` (= `up` followed by a restore). A lifecycle rule on the container must match the name `certprepper-*.zip`.

## Tests

`backend/exams/tests/tooling/` (needs Azurite; `test_export_packages.py` holds the round trip through `upload_packages`; the image installs `pyarrow` from `requirements-backup.txt`).

```
docker compose exec backend python manage.py test exams.tests.tooling
```
