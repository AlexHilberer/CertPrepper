# Architecture

The system on one page: what runs where, how the data is laid out, and the main flows from sign-in to backup. Each diagram links to the folder README that holds the details; the reasons behind the choices are in [`design-decisions.md`](design-decisions.md).

## System

A React app and a Django API run as Docker Compose services. Tables and queues live in PostgreSQL, blobs are files in a volume. Slow or model-heavy work runs outside the request path as queue-driven workers.

```mermaid
flowchart TB
    Browser["Browser<br/>React single-page app"] --> API["API<br/>Django + DRF, JSON only"]
    Assistant["AI assistant<br/>Claude, ChatGPT, any MCP client"] -->|"MCP"| MCP["MCP server"]
    API --> Store[("PostgreSQL<br/>tables, queues")]
    API --> Blobs[("Blob folder<br/>/blobs")]
    MCP --> Store
    API --> Model["Model server<br/>chat models, embeddings"]
    API -->|"queue messages"| Queues[["Queues in PostgreSQL"]]
    Queues --> Worker["import-worker<br/>process_imports --forever"]
    Queues --> Exporter["exporter<br/>PDF worker"]
    Worker --> Store
    Worker --> Model
    Exporter -->|"service-token API<br/>/api/export-service/"| API
```

| Part          | Folder                                                                             |
| ------------- | ---------------------------------------------------------------------------------- |
| React app     | [`frontend/`](../frontend/README.md)                                               |
| API           | [`backend/`](../backend/README.md), [`backend/exams/`](../backend/exams/README.md) |
| Data layer    | [`backend/exams/store/`](../backend/exams/store/README.md)                         |
| MCP server    | [`backend/mcp_server/`](../backend/mcp_server/README.md)                           |
| PDF worker    | [`exporter/`](../exporter/README.md)                                               |
| Compose stack | [`deployment/local/`](../deployment/local/README.md)                               |

## Backends and editions

The services read their platform from settings, each a short name or a dotted path, so the code stays the same while the storage, sign-in and hosting change. The compose stack uses the defaults.

```mermaid
flowchart LR
    subgraph Code["This repository"]
        Backend["backend/<br/>Django API, workers, MCP"]
        Frontend["frontend/"]
        Exporter["exporter/"]
    end
    Backend --> Seams["STORE_BACKEND, BLOB_BACKEND, QUEUE_BACKEND,<br/>AUTH_PROVIDER, MODEL_TOKEN_PROVIDER, MCP_IDENTITY"]
    Frontend --> Edition["VITE_EDITION<br/>shared/edition/"]
    Seams --> Defaults["postgres, filesystem, postgres,<br/>local password login"]
    Seams -.-> Other["Another edition's modules"]
```

Another edition (for example the Azure edition in the separate `certprepper-azure` repository) merges this repository and supplies its own backend classes and edition module. See [`deployment/local/`](../deployment/local/README.md), [`backend/exams/store/`](../backend/exams/store/README.md) and [`frontend/src/shared/edition/`](../frontend/src/shared/edition/README.md).

## Layers

Dependencies point one way in both halves of the code; architecture tests fail the build when a rule is broken.

```mermaid
flowchart LR
    subgraph Frontend
        direction TB
        app["app"] --> features["features"] --> domain["domain"] --> shared["shared"]
    end
    subgraph Backend
        direction TB
        core["core"] --> store["store"] --> ai["ai, accounts"] --> catalog["catalog"] --> questions["questions"] --> top["practice, imports, exports,<br/>admin_api"] --> assistants["assistants"]
    end
```

The backend arrows read "may be imported by". Frontend features never import each other; shared code lives in `domain` or `shared`. See [`frontend/src/`](../frontend/src/README.md) and [`backend/exams/`](../backend/exams/README.md).

## Data model

The store holds one table per kind of record (PostgreSQL by default, one `(partition_key, row_key, etag, props)` table each). Rows are addressed by partition and row key; filters use small typed columns next to the JSON document of the record. Pictures and PDFs are blobs.

```mermaid
erDiagram
    providers ||--o{ exams : "has"
    exams ||--o{ questions : "contains"
    exams ||--o{ panels : "case studies, scenarios"
    panels ||--o{ questions : "groups"
    questions ||--o| embeddings : "vector"
    questions ||--o| qchecks : "verifier verdict"
    questions ||--o{ flags : "reported by users"
    users ||--o{ progress : "per exam"
    users ||--o{ study : "memory, tags, marks per exam"
    users ||--o{ attempts : "exam mode"
    exams ||--o{ exports : "PDF per kind"
    imports ||--o{ importitems : "one per candidate"
```

Reads that every request repeats are kept for a few seconds in the process (`[cache] ttl_seconds`): the lists of providers and exams, and the light question rows of one exam on the read paths. The process drops them when it writes the same data; another instance catches up after the lifetime. A change to the layout of stored rows is additive: the code answers the same on old rows and a manage command (`index_users`, run by hand) brings them to the faster layout afterwards.

Details and the ownership of tables and containers: [`backend/exams/store/`](../backend/exams/store/README.md).

## Study modes

Practice, exam and index cards share one memory; practice and index cards also share one scope. The scope narrows which questions a mode uses (areas, question kinds and, per person, tags, the difficult mark and memory); an exam always draws at random from all verified questions. The memory is a Leitner box per question in the person's `study` record, fed by the results of every mode.

```mermaid
flowchart LR
    Scope["Scope<br/>areas, kinds, my tags,<br/>difficult, memory"] --> Practice["Practice"]
    Scope --> Cards["Index cards"]
    Practice -->|"results"| Study[("study record<br/>box, counts per mode,<br/>tags, marks,<br/>hidden questions")]
    Exam -->|"results"| Study
    Cards -->|"results"| Study
    Study -->|"memory, tags"| Scope
    Study --> Stats["Statistics<br/>delete per question, mode or all"]
```

See [`backend/exams/study/`](../backend/exams/study/README.md) and [`frontend/src/domain/study/`](../frontend/src/domain/study/README.md).

## Sign-in and start-up

The `AUTH_PROVIDER` decides who is signed in. The default `local` provider checks a username and password from the environment and sets a signed cookie. A provider for an external identity can take the identity from the platform (a header) instead; the frontend edition module then reads the sign-in state without calling the API. The app asks the API first whether anyone is signed in: nobody signed in shows the sign-in at once, otherwise the loading screen runs while the sign-in check and the start page data load in parallel.

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as API
    B->>A: /api/auth/config/ and /api/auth/me/
    alt not signed in
        A-->>B: 401
        B->>B: show the sign-in
    else signed in
        par in parallel
            B->>A: user
        and
            B->>A: providers and exams
        and
            B->>A: pinned exams, badges
        end
        A-->>B: user and start page data
        B->>B: loading screen ends, start page renders
    end
```

The `local` mode is described in [`backend/exams/accounts/`](../backend/exams/accounts/README.md); the start-up code is in [`frontend/src/shared/session/`](../frontend/src/shared/session/README.md).

## Import pipeline

Questions enter the system only as a PDF or a ZIP. Both go through the same stages, so what a person uploads and what the bank load uses are checked identically.

```mermaid
flowchart TB
    Upload["Upload in pieces"] --> Start["Choose exam"] --> Queue[["import-jobs queue"]]
    Queue --> Agent["Import worker"]
    Agent -->|ZIP| Zip["Read JSON and pictures"]
    Agent -->|PDF| Pdf["Windows, stitching,<br/>answers, conversion"]
    Zip --> Stage["Candidates"]
    Pdf --> Stage
    Stage --> Gate["Areas, completeness gate,<br/>duplicate matching"]
    Gate --> Review["Review by the uploader"]
    Review --> Commit["Commit as Unverified"]
    Commit --> Counts["Recount exam,<br/>refresh embeddings"]
```

See [`backend/exams/imports/`](../backend/exams/imports/README.md) and its sub-folders.

## Question lifecycle and verification

A question is Unverified until a maintainer verifies it. The creator can edit it while it is Unverified and it stays so, an edit by a maintainer or admin verifies it at once, a maintainer can set a verified question back to Unverified, and a change the verifier proposes and applies returns it to Unverified; the earlier version is kept and can be restored while nobody has edited the question since. Retired and deleted are marks on the row, not statuses.

```mermaid
stateDiagram-v2
    [*] --> Unverified: submitted or imported
    Unverified --> Verified: maintainer verifies
    Unverified --> Unverified: creator edits
    Unverified --> Verified: maintainer edits
    Verified --> Verified: maintainer edits
    Verified --> Unverified: maintainer sets it back
    Verified --> Unverified: verifier proposal applied
    Unverified --> Verified: previous version restored
```

See [`backend/exams/questions/`](../backend/exams/questions/README.md). The `verify-requests` queue is read by a verifier that an edition provides; the compose stack has none.

## PDF export

```mermaid
flowchart LR
    Admin["Refresh request or app.weekly"] --> Q[["export-requests queue"]]
    Q --> Worker["PDF worker<br/>pandoc + LuaLaTeX"]
    Worker --> Blob[("exports container<br/>blob folder")]
    Blob --> Download["Download by learners"]
```

See [`exporter/`](../exporter/README.md) and [`backend/exams/exports/`](../backend/exams/exports/README.md).

## Backup and restore

One archive holds every table as Parquet plus the pictures. `backup_data` and the admin button write the same archive; an empty system restores the newest one on start.

```mermaid
flowchart LR
    Weekly["backup_data<br/>from cron"] --> Backup["export.backup"]
    Button["Admin: Back up now"] --> Req[["backup-requests queue"]] --> Backup
    Backup --> Zip[("backups container<br/>certprepper-stamp.zip")]
    Zip --> Restore["restore, on first start or by hand"]
    Zip --> Check["restore_data --verify, read only"]
    Restore --> System[("Tables and images")]
```

See [`backend/exams/backup/`](../backend/exams/backup/README.md) and [`runbook-recovery.md`](runbook-recovery.md).
