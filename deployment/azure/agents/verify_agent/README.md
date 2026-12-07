# agents/verify_agent

The verify agent is a Foundry hosted agent that checks exam questions against Microsoft Learn: a model with the Learn tool, run inside an Agent Framework workflow behind the Responses protocol.

## Purpose

It checks questions against current Microsoft Learn documentation and stores a verdict with cited sources. When the verdict is `outdated`, `answer_differs` or `ambiguous` and its sources support a correction (`corrected_stem`, `corrected_explanation`, `corrected_answers`), the backend applies it: the question becomes unverified and keeps its previous version for an admin to accept or restore.

## Where it fits

`manage.py verify_questions <exam> --limit N` queues one `verify-requests` message `{exam, numbers}`. The Function's `dispatch_verify` trigger posts it to the agent (`VERIFY_AGENT_URL`). `manage.py verify_report <exam>` summarises the stored results.

```mermaid
flowchart LR
  cmd["verify_questions"] -->|"{exam, numbers}"| q[("verify-requests queue")]
  q --> fn["dispatch_verify Function"]
  fn -->|"Responses request"| agent["Hosted agent: run_verify"]
  agent -->|"3 questions at a time"| model["Terra deployment with Learn MCP tool"]
  model -->|"Verdict"| agent
  agent -->|"save_result"| qc[("qchecks table")]
```

## Files

| File               | What it does                                                                                                                                                                                                                                                                         |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `main.py`          | `VerifyRequest`, the `Verdict` schema and `run_verify`, which [`common.host.serve`](../common/README.md) hosts behind the Responses protocol, or, started with `--queue [--once]`, `serve_queue` runs on the `verify-requests` queue (the job used with an external model provider). |
| `requirements.txt` | Pinned prerelease hosting packages and the OpenAI client of the Agent Framework.                                                                                                                                                                                                     |

## How it works

- The workflow's single executor builds an `Agent` on the `pdf` deployment through `OpenAIChatClient` (the Responses API) with the agent's identity; with the provider `openai` (the server of the `pdf` use, see `exams/ai/connection.py`) `model_client` uses `OpenAIChatCompletionClient` against `MODEL_ENDPOINT` with `MODEL_API_KEY`. Its only tool is the Learn MCP server (`https://learn.microsoft.com/api/mcp`) restricted to `microsoft_docs_search` and `microsoft_docs_fetch`.
- Questions are checked `VERIFY_PARALLEL` at a time (default 3). The model receives the question text and up to four exhibit pictures, each under 4 MB, and answers with a structured `Verdict`: `ok`, `outdated`, `answer_differs`, `ambiguous` or `inconclusive`, with sources and confidence.
- `exams.questions.verification.save_result` normalises the verdict and stores it in `qchecks`. A question that cannot be checked is stored as `failed`. When the model call is refused by the monthly cost control (HTTP 429, `Budget exceeded for cost control` or `budget_exceeded` in the error), the question is stored as `failed` with a reset hint and the rest of the batch is not sent to the model, so those questions stay pending.
- A question edited while the model worked is judged again on its new text without applying a correction; if it changes a second time it counts as `changed` and is skipped.
- The agent instructions (verdict meanings, citation and correction rules) are in `prompt.md` next to `main.py`.
- Build and deployment (`deploy.sh agents verify`, agent `certprepper-verify`) are in the [deploy README](../../README.md). The dispatcher is disabled while `verify_agent_url` is empty in Terraform.

## Interfaces

| Item         | Value                                                                                                           |
| ------------ | --------------------------------------------------------------------------------------------------------------- |
| Protocol     | Responses on port 8088                                                                                          |
| Request text | JSON `{"exam": "<slug>", "numbers": [1, 2]}`                                                                    |
| Environment  | `LEARN_MCP_URL` (default the Learn server), `VERIFY_PARALLEL`, plus the `agent_environment` output of Terraform |
| Output       | One row per question in the `qchecks` table                                                                     |

## Tests

The hosting scaffold is tested in `deployment/azure/agents/tests/test_host.py` and the budget stop in `deployment/azure/agents/tests/test_verify_budget.py` (fake modules, no Agent Framework needed); the verification logic is tested with the backend suite.
