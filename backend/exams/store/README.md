# store

## Purpose

The data layer: every read and write of Azure Table Storage, Blob Storage and Storage Queues goes through this package. It holds the record dataclasses, one module per table, the blob helpers and the rules that make writes safe (chunked JSON documents, light columns for cheap scans, ETag concurrency, soft delete with purge cascades). Azurite stands in for the storage account locally.

## Where it fits

Second layer of `backend/exams/`: it imports `core` (error types, input parsing) and `config.system_config`, nothing above. `ai`, `accounts`, `catalog`, `questions`, `practice`, `imports`, `exports`, `admin_api`, `assistants`, `media`, the management commands, [backup](../backup/README.md) and the separate [MCP server](../../mcp_server/README.md) import it. Views never call the Azure SDKs directly.

```mermaid
flowchart LR
    views["Views and services"] --> modules["store modules"]
    modules --> tables[("Tables")]
    modules --> blobs[("Blob containers")]
    modules --> queues[["Queues"]]
    modules --> clients["clients.py: cached SDK clients"]
    clients --> az["Azure Storage or Azurite"]
```

## Files

| File | What it does |
|------|--------------|
| `attempts.py` | Attempts store (one row per attempt, listed per user with a key range). |
| `catalog.py` | Catalog store (providers, exams: list, get, save, remove; soft-deleted ones hidden unless asked for). |
| `clients.py` | One cached table, blob and queue client per process (connection string or managed identity), the lists of tables, containers and queues, `create_storage` (one `cached_client(kind, service_class)` builds the three service clients). |
| `concurrency.py` | `modify` and `modify_record`: read, change, write only if the ETag is unchanged, retry up to 5 times, then `UpdateConflict`. |
| `documents.py` | `encode` and `decode`: a JSON document spread over string properties `d00`, `d01`, ... of one table entity. |
| `embeddings.py` | Packed float32 vectors per question (full text and stem) with text hash and model, for duplicate detection. |
| `exports.py` | Export-records store (one row per exam and PDF key). |
| `backups.py` | Backup-request records (table `backuprequests`, partition `req`): get, save, newest, `is_open` (queued or running and not stale), `claim_lock` (atomic row `lock/open`, takeover only of a finished or stale holder), `create_request` (claim, record, queue message; `BackupBusy` when taken). |
| `checks.py` | Verifier-check store (`qchecks`: one document per question with the verdict, sources and the question hash it was made for). |
| `files.py` | Blob helpers: put, get, ranges, streaming, staged blocks for big uploads, discarding unfinished uploads, delete by prefix. |
| `flags.py` | Flags store (reports on questions). |
| `images.py` | `store_image` (random name into `uploads`), `is_crop_record(name)` and the small JSON record that remembers what a cropped picture was cut from. |
| `import_files.py` | Blob names of a PDF import in the `imports` container: page renders, model windows, wide-crop records. |
| `imports.py` | Import jobs and their candidate items, summaries for the review, the import queue messages (`queue_of(action)` picks the queue), progress. |
| `lifecycle.py` | Soft delete and restore of exams and providers, purge cascades, `recount` (refresh counts and bump `Exam.version`; the counts are computed inside the optimistic retry). |
| `mcp_vault.py` | Expiring records of the MCP server's OAuth flow (apps, pending sign-ins, codes, hashed tokens). |
| `study.py` | One row per user and exam: what the person knows of each question (Leitner box, results per study mode), their tags, difficult marks and the questions they hid for themselves, merged safely under concurrent saves. |
| `panels.py` | Panels store (case studies and scenarios of an exam). |
| `progress.py` | One row per user and exam: results and remembered answers, merged safely under concurrent saves. |
| `questions.py` | Questions store (create, save with version check, batch save, scan, fetch, delete, numbering). |
| `question_text.py` | `clean`, `similarity_parts` and `search_text`: the cleaned text of a question, shared by the embeddings and the `search` column. |
| `records.py` | The dataclasses (`Provider`, `Exam`, `Panel`, `Question`, `Flag`, `ExportRecord`, `Progress`, `Study`, `Attempt`, `User`) and `now_iso`. |
| `tables.py` | Shared helpers over one partition: `get_record`, `list_records`, `save_record`, `delete_row`, `delete_rows`, `delete_partition`, `upsert_batched` (100 rows / 3 MB per transaction), `query_by_rows` (OR-queries of `FETCH_SIZE` 40 keys) and `number_key` (the zero-padded row key `000042`). Also the shared `BATCH_SIZE`, `BATCH_BYTES`, `FETCH_SIZE`. |
| `users.py` | Users store (list, find by username, concurrency-safe update). |

## How it works

| Module | Table or container it owns |
|--------|----------------------------|
| `catalog.py` | `providers` (partition `p`, row slug), `exams` (partition `e`, row slug) |
| `panels.py`, `questions.py`, `embeddings.py` | `panels`, `questions`, `embeddings` (partition exam slug, row question number or panel id) |
| `users.py`, `progress.py`, `study.py`, `attempts.py`, `flags.py` | `users`, `progress`, `study` (partition user id, row exam slug), `attempts`, `flags` |
| `exports.py`, `checks.py`, `backups.py` | `exports`, `qchecks`, `backuprequests` |
| `imports.py` | `imports`, `importitems` |
| `mcp_vault.py` | `mcpclients`, `mcpstates`, `mcpcodes`, `mcptokens` |
| `files.py`, `images.py`, `import_files.py` | blob containers `media`, `uploads`, `exports`, `imports`, `backups` |

```mermaid
flowchart TB
    read["Read entity and its ETag"] --> change["Apply the change"]
    change --> write["Write with If-Not-Modified on the ETag"]
    write -->|accepted| done["Saved"]
    write -->|"ETag differs, fewer than 5 attempts"| read
    write -->|"5 attempts used"| fail["UpdateConflict"]
```

- **Documents.** A record is stored as compact JSON in properties `d00`, `d01`, ... of 30,000 characters each (a string property holds at most 32K characters). The whole document may not exceed 480,000 characters, else `DocumentTooLarge` (the API answers 413). `decode` joins the chunks in name order.
- **Light columns.** Next to the document an entity can carry a few plain columns so that lists, counts and filters scan without downloading documents. Questions carry `search` (lowercase cleaned stem and answers, at most 4000 characters, written by `entity_of` on every save; `search_texts` reads it, `index_search` backfills it) and `number, status, type, area_id, panel_id, panel_kind, accepted, retired, deleted_at, deleted_by, created_by, created_at, verified_by, verified_at`; panels `kind, title, ref`; flags `user, status, kind, number, created_at`; import jobs `user, status, exam, created_at`; import items `category, decision, top_score, type`. `questions.scan(exam, retired="hide"|"show"|"only")` returns only those columns, ordered by number, and hides deleted rows unless `include_deleted=True`; the keywords `status`, `created_by_set`, `verified_at_set`, `deleted_only` and `area_unset_or_type` narrow it, so callers never write a filter string; `columns=questions.LEAN_COLUMNS` selects only the seven columns the browse presets read (about half the scan time on 30,000 rows, the others come back as None). `questions.fetch_exam(exam, numbers)` reads documents with one partition query, which beats point lookups once a good part of the exam is wanted.
- **Keys.** Question rows are `<number:06d>` inside the exam's partition, so one exam is one partition. Attempts use rows `<user>|<id>` and are listed with a key range (`}` sorts right after `|`). Flags use `<number:06d>|<id>`. Single-partition tables use a constant partition (`p`, `e`, `u`, `job`).
- **Concurrency.** `concurrency.modify` reads the entity, applies the change and writes with `If-Not-Modified` on the ETag, retrying up to 5 times; a missing row is started by `create()`. Users, flags, progress and import jobs go through `modify_record`. Questions are different: `get_question` and `fetch` put the row's ETag on `question.version`, and `save_question` writes only if it still matches, otherwise `QuestionChanged` (a 409). A question without a version is upserted, which the importer relies on.
- **Batching.** Transactions hold at most 100 operations and 4 MB, so `tables.upsert_batched` (behind `save_questions` and `save_items`) and `delete_rows` cut batches by count (`BATCH_SIZE`) and by about 3 MB (`backup/restore.py` keeps its own copy of `BATCH_BYTES`). Batched reads (`tables.query_by_rows`, `questions.fetch`) group `FETCH_SIZE` (40) keys per query because the filter length is limited, and query parameters must be separated from parentheses by spaces.
- **Delete.** Deleting is soft: `deleted_at` on questions, exams and providers. A provider's exams get the provider's timestamp, so a restore brings back exactly those. `lifecycle.delete_exam` and `delete_provider` purge for good: questions, panels, exports (rows and PDFs), progress, attempts, flags, embeddings, media and uploaded images, and the exam from every maintainer's list. `lifecycle.recount` refreshes `Exam.counts` and sets `Exam.version`; a stored PDF is outdated when its `source_version` no longer matches that version.
- **Clients.** `cached_client` keeps one client per service and account for the process. With `STORAGE_CONNECTION_STRING` it uses that, otherwise the managed identity named by `AZURE_CLIENT_ID` (or `DefaultAzureCredential` when it is unset) against `STORAGE_ACCOUNT_NAME`. Table names get `STORAGE_PREFIX` in front (tests give each case its own prefix); container and queue names are lower-cased with `_` turned into `-`.
- **Big blobs.** `stage_block` and `commit_blocks` build a blob from numbered pieces; `discard_upload` also removes staged but uncommitted pieces of an interrupted upload.
- **Design rules.** Table Storage has no joins, counts or offsets, so lists scan one partition and page in Python, and statistics scan across partitions with the `created_by_set` and `verified_at_set` filters; a feature that needs a count per row needs a light column for it. An exam row is changed with `catalog.update_exam` (ETag retry), never read, edited and saved with `save_exam`, which is for creating exams (`progress.forget_question` retries the same way). A write path that changes a question calls `lifecycle.recount`, so counts stay fresh and PDFs are rebuilt. A deleted question's number is never reused, because `next_number` counts deleted rows too. `list_panel_summaries` falls back to a full read for panel rows that lack the `title` column.

## Interfaces

- Tables: `providers`, `exams`, `panels`, `questions`, `users`, `exports`, `progress`, `study`, `attempts`, `flags`, `embeddings`, `qchecks`, `imports`, `importitems`, `mcpclients`, `mcpstates`, `mcpcodes`, `mcptokens`, `backuprequests`.
- Blob containers: `media`, `uploads`, `exports`, `imports`, `backups`. Queues: `verify-requests` (the verifier agent), `backup-requests` (`{id}` of a `backuprequests` record, see `backups.py`), `export-requests` and one per kind of import work: `import-jobs` (`process`, `delete`, `bulk`), `import-commit` (`commit`) and `import-embed` (`embed`); import messages look like `{job, action, ...}`.
- Settings: `STORAGE_CONNECTION_STRING`, `STORAGE_ACCOUNT_NAME`, `STORAGE_PREFIX` (read in `config/settings.py`), `[progress] max_responses_chars` in `system.toml`.
- `clients.create_storage()` creates every table, container and queue that is missing; the backend calls it on start. In Azure with shared-key access off, a connection string does not work; the identity needs a storage data role.

## Tests

`backend/exams/tests/store/` (concurrency, scans, import store). They need Azurite (`docker compose up -d azurite`); `support.StorageTestCase` gives each test its own prefixed tables and containers.

```
docker compose exec backend python manage.py test --parallel 4 exams.tests.store
```
