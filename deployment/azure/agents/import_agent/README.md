# agents/import_agent

The import agent runs the import pipeline as a Foundry hosted agent: an Agent Framework workflow behind the Responses protocol.

## Purpose

It processes import jobs, import commits and embedding requests, running the same code as the local import worker.

## Where it fits

A queue message on `import-jobs`, `import-commit` or `import-embed` triggers a Function dispatcher. The dispatcher posts the message text as the `input` of a background response (`store=true`, `background=true`) to the agent's Responses URL, authenticated with the Function's identity. The workflow calls `exams.management.commands.process_imports.handle_content`, which runs the pipeline.

```mermaid
sequenceDiagram
  participant Q as Queue import-*
  participant F as Function dispatcher
  participant A as Hosted agent
  participant P as handle_content
  participant S as Storage tables and blobs
  Q->>F: queue trigger
  F->>A: POST input, store, background
  A->>P: ImportRequest as JSON
  P->>S: read job, write results
  P-->>A: finished
  A-->>F: response accepted
```

## Files

| File | What it does |
|------|--------------|
| `main.py` | `ImportRequest` (the message) and `run_import`, which [`common.host.serve`](../common/README.md) hosts behind the Responses protocol. |
| `requirements.txt` | Pinned prerelease Agent Framework hosting packages. |

## How it works

- `ImportRequest` carries `job`, `action` (default `process`), `exam`, `number` and `operation`. An embed message names an exam and a question number; every other action names a job.
- `run_import` opens one OpenTelemetry span per request (`certprepper.<action>`) and runs `handle_content` in a thread. The hosting package exports the traces; they need the project's Application Insights connection (`agent.tf`) and an agent version created after it exists.
- The Function deletes the queue message once the dispatcher call succeeds. If the call fails, the queue trigger retries it and then poisons the message. A crash after the agent accepted the request is covered by the resilient background mode.
- The dispatchers are disabled while `import_agent_url` is empty in Terraform.
- Foundry rejects `FOUNDRY_*` and `AGENT_*` environment variables on a hosted agent, so the model settings reach the backend as `MODEL_*` (the `agent_environment` Terraform output).
- Build and deployment (`deploy.sh agents import`, agent `certprepper-import`) are in the [deploy README](../../README.md).

## Interfaces

| Item | Value |
|------|-------|
| Protocol | Responses on port 8088 |
| Request text | JSON of `ImportRequest` |
| Environment | From the `agent_environment` output: `STORAGE_ACCOUNT_NAME`, `MODEL_AUTH`, `MODEL_ENDPOINT`, `MODEL_EMBEDDINGS_DEPLOYMENT`, `MODEL_PDF_DEPLOYMENT`, `MODEL_ASSISTANT_DEPLOYMENT` |

## Tests

The hosting scaffold is tested in `deployment/azure/agents/tests/test_host.py` (see [`deployment/azure/agents/common`](../common/README.md)). The pipeline it calls is tested with the backend suite.
