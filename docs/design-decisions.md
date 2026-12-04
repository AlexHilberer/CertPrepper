# Design decisions

The decisions that shape CertPrepper, each with the reason and the trade-off accepted. The folder READMEs linked in each section hold the details; the [root README](../README.md) gives the overview.

```mermaid
flowchart TB
    B["Browser: React app"] --> SWA["Edge: Static Web App, Entra sign-in"]
    SWA -->|"identity header"| API["API: Django on a Flex Function"]
    API --> ST[("Storage: tables, blobs, queues")]
    ST -->|"queue messages"| JOBS["Jobs: Container Apps, scale to zero"]
    ST -->|"queue triggers"| DISP["Dispatchers in the Function app"]
    DISP --> AG["Hosted agents: import and verify"]
    JOBS --> ST
    AG --> ST
```

### Azure Table Storage is the only database

| | |
|---|---|
| Decision | Questions, users, progress, imports and flags live in Table Storage. Each record is one JSON document, next to a few typed "light" columns (status, area, retired, number) that lists and filters read without downloading documents. There is no relational database. |
| Why | A bank of about 30,000 questions is read mostly by exam, which is one partition. A relational store was built and measured against it: user-facing reads were not faster, and it would have added a paused tier, firewall rules and SQL users. Table Storage is pay per use. |
| Trade-off | No joins, counts or secondary indexes, so statistics scan light columns and a document is limited in size. The [store module](../backend/exams/store/README.md) hides this behind one API. |

### Optimistic concurrency with ETags

| | |
|---|---|
| Decision | Every read-modify-write sends the row's ETag back and succeeds only if nobody wrote in between. Shared records retry up to five times; a question exposes its ETag as `version` and a stale save answers 409. |
| Why | Many people edit, verify and review at once, and locks do not exist in Table Storage. Conflicts are rare, so retrying is cheaper than locking. |
| Trade-off | A client holding an old version must reload and redo its edit. |

### One public question format with a single adapter

| | |
|---|---|
| Decision | Questions are exchanged as `certprepper-questions/v2`. One adapter (`to_internal`, `from_internal`) translates to the internal shape used by storage, grading and PDF export. Package export writes the same format, so a backup of the bank can be loaded again. |
| Why | A documented format lets people and models produce questions without knowing the internal layout, and the internal shape can change in one place. |
| Trade-off | Every format feature needs a mapping in both directions and tests for the round trip. |

Details: [question format](../backend/exams/questions/schema/README.md), [formats](../backend/exams/imports/formats/README.md).

### Uploads are PDF or ZIP only

| | |
|---|---|
| Decision | A user uploads a PDF dump or a ZIP (one JSON file plus pictures). A bare JSON file is refused. Files travel through the API in blocks of 4 MB. |
| Why | A ZIP keeps pictures with their questions and is opened by a safe reader (size limits, no path tricks). Sending blocks through the API avoids storage links for browsers and fits the 45-second request limit of Static Web Apps. |
| Trade-off | Large uploads take several requests, and the storage account stays closed to browsers. |

Details: [imports](../backend/exams/imports/README.md).

### One import path for users and for the bank load

| | |
|---|---|
| Decision | The initial bank load (`upload_packages`) runs through the same worker steps as a user upload: read, picture-to-text, area stage, completeness check, validation, duplicate matching, review or auto-approve, commit. Auto-approve is available to admins only. |
| Why | One path means one set of rules for validation, ids, pictures and areas, and one test suite. |
| Trade-off | Loading 130 exams takes an hour or more because every question goes through the full pipeline. |

Details: [imports](../backend/exams/imports/README.md), [jobs](../backend/exams/imports/jobs/README.md).

### Model calls sit inside deterministic pipeline code

| | |
|---|---|
| Decision | A fixed pipeline calls the model for one narrow task each (read a window, convert a question, sort into areas, check completeness) with strict output schemas. No model chooses the next step, and PDF text is treated as untrusted input. |
| Why | A fixed order is testable without a model, repeatable, and cheap to resume because every model result is stored. |
| Trade-off | New behaviour needs code, not a prompt. |

Details: [imports](../backend/exams/imports/README.md), [pdf](../backend/exams/imports/pdf/README.md), [ai](../backend/exams/ai/README.md).

### Completeness gate and duplicate detection before review

| | |
|---|---|
| Decision | A completeness check discards questions with a severe defect (missing exhibit or answers, cut-off stem) with a reason, and a reviewer can restore them. Duplicates are found by embeddings: the three closest existing questions are shown with scores, and a threshold in the configuration marks a candidate as a possible duplicate. |
| Why | Reviewers should spend time on questions, not on broken or repeated ones. |
| Trade-off | The gate can discard a good question; it is tolerant by design and a model failure flags nothing. |

Details: [jobs](../backend/exams/imports/jobs/README.md), [matching](../backend/exams/imports/matching/README.md).

### Nothing a model produces goes live unreviewed

| | |
|---|---|
| Decision | Imported candidates wait in staging until a person accepts them, and accepted questions are Unverified. A verifier correction also makes a question Unverified, and the question keeps its `previous` version so an admin can accept the change or restore the old text. |
| Why | A wrong model answer in an exam bank costs more than a slow review. |
| Trade-off | Maintainers carry a review queue. |

Details: [questions](../backend/exams/questions/README.md), [verify agent](../deployment/azure/agents/verify_agent/README.md), [review screens](../frontend/src/features/review/README.md).

### A used-up model budget stops work cleanly and resumes by itself

**Decision.** The Foundry resource has a monthly cost control. A call it refuses (429 with `x-ms-budget-cause: budget_exceeded`) is recognised without retries; an import fails with the reason and the date of the next reset, and a weekly job queues it again after the reset day (`[budget] reset_day`). **Why.** Without it the many stages that tolerate a failed model call would finish an import with silently degraded content. **Trade-off.** The signal is a preview feature of the platform, so detection checks both the header and the message text.

### One study record for every mode, with Leitner boxes

| | |
|---|---|
| Decision | Practice, exam mode and index cards share one memory (what the person knows); practice and index cards also share one scope (which questions), while an exam always draws at random from all verified questions. Each person has one `study` record per exam: a Leitner box from 0 to 5 per question, counts of good, partial and wrong answers per mode, their tags and a difficult mark. Every mode reports its results into it; right moves a question up one box, partly right keeps it, wrong sends it back to box 1. Index cards draw the next question with weights per box (a question in box 1 is eight times as likely as one in box 4), and the filter menu of practice and index cards offers tags, the difficult mark and memory. |
| Why | A wrong answer in practice should make a question come back in the cards and show up as Poor in the filters; separate bookkeeping per mode would not. Boxes without due dates suit learning in sessions before an exam. Other tools schedule on a calendar: Anki's scheduler ([manual](https://docs.ankiweb.net/faqs/what-spaced-repetition-algorithm), [deck options](https://docs.ankiweb.net/deck-options.html)) keeps an ease (start 2.5) and an interval per card and stretches the interval after each success; its newer FSRS model fits stability and difficulty to the review history for a target retention. StudySmarter ([help](https://studysmarter.zendesk.com/hc/en-gb/articles/5617520656924)) takes a rating per card and publishes no intervals. Both need regular daily use to pay off. |
| Trade-off | A box says how well a question went, not when to review it, so there is no due list. One document per person and exam is read and written whole; it stays small (a few hundred bytes per question) and merges concurrent saves with ETags. Exam answers count like any other result, including questions left blank. |

### Hiding a question is personal and visible to admins

| | |
|---|---|
| Decision | A person's "delete" of a question in a study mode only hides it for them (stored in their study record); maintainers and admins can still delete it for everyone, and the last purge stays admin-only. Admins see in Admin → Hidden how many people hid which question. |
| Why | A normal user must not change the bank for others, but "I never want to see this again" is a useful, honest signal. Many hides of one question usually mean it is wrong, outdated or unclear. |
| Trade-off | The admin view reads every person's study rows (a table scan), which is fine at this size. A hidden question is shared with nobody, so it never counts as a flag and needs no review. |

Details: [study](../backend/exams/study/README.md), [study](../frontend/src/domain/study/README.md).

### Long-running model work runs as hosted Foundry agents

| | |
|---|---|
| Decision | The import pipeline and the question verifier are Microsoft Agent Framework workflows hosted as Foundry agents behind the Responses protocol. Queue-triggered functions in the API app forward each message to the agent. The verifier uses the Microsoft Learn tool and cites its sources. |
| Why | Agents bring an identity per agent, tracing, versioned releases and crash recovery. The pipeline code runs unchanged inside them, so it stays testable without Azure. |
| Trade-off | The hosting packages are prerelease and pinned, and a queue message is deleted once the agent accepts it, so only checkpointed recovery covers a crash. |

Details: [import agent](../deployment/azure/agents/import_agent/README.md), [verify agent](../deployment/azure/agents/verify_agent/README.md).

### Foundry is optional on Azure

| | |
|---|---|
| Decision | `MODEL_PROVIDER` in `deployment/azure/.env` is `foundry` (default) or `external`. With `external` Terraform creates no Foundry resources, the API and jobs get an OpenAI-compatible endpoint, model names and a key from Key Vault, and import and verify run on queue-triggered Container Apps jobs instead of hosted agents (the verifier through `serve_queue`, the import through `process_imports --once`). |
| Why | Deploying to Azure should not force Microsoft models: the application already speaks to any OpenAI-compatible server locally, and hosted agents are the only part that needs Foundry. |
| Trade-off | An external model must support strict JSON schemas, tool calls and images; embeddings of another model are not comparable, so `deploy.sh embed` must run after a switch; no agent tracing in the Foundry portal. |

Details: [Azure deployment](../deployment/azure/README.md), [Terraform](../deployment/azure/terraform/README.md).

### Deterministic jobs are Container Apps jobs scaled by the queue

| | |
|---|---|
| Decision | The PDF export worker, the weekly rebuild, the importer and the backup run as Container Apps jobs. Event-triggered jobs use an `azure-queue` scale rule that authenticates with the jobs' managed identity and run from zero to a few executions, one per message. |
| Why | Work that needs no model reasoning does not need an agent. Scaling to zero keeps idle cost near nothing. |
| Trade-off | Identity-based scale rules cannot be expressed by the standard Terraform provider, so these resources use `azapi`. |

Details: [Terraform](../deployment/azure/terraform/README.md), [exports](../backend/exams/exports/README.md).

### Two deployments: self-hosted and Azure

| | |
|---|---|
| Decision | The product runs in exactly two ways. Self-hosted (`deployment/local/`) is Docker Compose with Azurite, one password account from `.env` and any model server. Azure (`deployment/azure/`) is Terraform, Static Web Apps sign-in with Microsoft Entra and Foundry. `AUTH_MODE` is `local` or `azure`. In Azure the Static Web App passes an identity header that the API trusts because only the Static Web App can reach the Function; unsafe requests carry a guard header instead of a CSRF cookie. |
| Why | A self-hoster needs no Microsoft account and no Azure resources; the application code is the same in both, only the sign-in, the storage account and the hosting around it differ. The model client talks to Azure Foundry or to any OpenAI-compatible server, chosen by `MODEL_PROVIDER`. |
| Trade-off | The Function must stay publicly reachable behind its link, and Static Web Apps drops cookies from API responses, so the guard header is the only cross-site protection. The verifier agent and the hosted agents exist in Azure only; a self-hosted installation imports with the worker container and has no verifier. |

Details: [accounts](../backend/exams/accounts/README.md).

### Identity-only access to Azure resources

| | |
|---|---|
| Decision | Shared keys on storage and keys on Foundry are off. The API, jobs, MCP server and agents each have a managed identity with least-privilege roles, all declared in Terraform. Key Vault holds only what cannot be an identity. |
| Why | There are no account keys to leak or rotate. |
| Trade-off | Services keep public endpoints protected by Entra roles alone, because no virtual network is used. Role changes take time to propagate. |

Details: [Terraform](../deployment/azure/terraform/README.md).

### One backup archive per backup

| | |
|---|---|
| Decision | A backup is one zip: every table as a Parquet file, the pictures as they are, and a manifest with row counts. A weekly job writes it, the newest archive is restored on redeploy, and a storage lifecycle rule cools, archives and deletes old ones. Admins can also request a backup from the app. |
| Why | One file is easy to copy, verify and open with standard tools, and Table Storage has no point-in-time restore. |
| Trade-off | Every backup is full, with no de-duplication, and restore needs an empty system unless `--overwrite` is given. |

Details: [backup](../backend/exams/backup/README.md), [recovery runbook](runbook-recovery.md).

### Layer rules enforced by tests

| | |
|---|---|
| Decision | Backend areas import only from areas above them (`core`, `store`, `ai`, `accounts`, `catalog`, `questions`, then the feature areas), enforced by `tests/architecture/test_layers.py`. The frontend follows shared, domain, features, app, enforced by `src/architecture.test.js`, and no feature imports another. |
| Why | Rules that a test enforces survive growth; rules in a document do not. |
| Trade-off | Shared behaviour must be moved down a layer instead of imported sideways. |

Details: [backend areas](../backend/exams/README.md), [frontend](../frontend/src/README.md), [architecture test](../backend/exams/tests/README.md).

### Short-lived in-process copies and additive layout changes

| | |
|---|---|
| Decision | The catalog lists and an exam's light question rows are kept 30 seconds in each process, dropped by that process's own writes. A new column on stored rows is optional: readers fall back to the old path when it is missing, and a manage command fills it in. |
| Why | Every request listed the whole catalog and scanned the exam's rows; Table Storage has no joins or counts, and a scaled-to-zero Function pays for each round trip. Additive changes let the code deploy before the data is migrated and roll back without a data step. |
| Trade-off | Another instance shows a changed exam or question list up to 30 seconds late (set `[cache] ttl_seconds` to 0 to turn the copies off); anything that decides on rows (numbering, counts, imports) reads fresh. |

### Neon dark theme with calm learning pages

| | |
|---|---|
| Decision | The dark theme uses the Previsionz palette (black, cyan to blue) with glow, gradients and a little motion on the start page, catalog, exam page, statistics and shell; the light theme uses the same colours in a business look without terminal cues. Practice, a running exam and an index card session are a focus zone without those effects. |
| Why | The app should look like the brand and feel lively where people browse, while the pages where people learn stay quiet so attention goes to the question. |
| Trade-off | Two looks inside each theme; a new learning page must call `useFocusZone` to stay calm. |

### Fast start behind a loading screen

| | |
|---|---|
| Decision | The app runs its start-up calls at once and shows an animated loading screen until sign-in has settled and the start page data has arrived (at least two seconds). |
| Why | A Flex Function can be cold, and one visible wait is better than several staggered ones. |
| Trade-off | A short minimum wait even when everything is quick. |

Details: [app shell](../frontend/src/app/README.md).
