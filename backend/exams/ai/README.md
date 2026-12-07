# ai

## Purpose

Everything that talks to the hosted models: the chat client with strict JSON answers, the embeddings client, duplicate detection by meaning, the conversion of text-only pictures to Markdown, and the loader for the prompt files. The PDF importer, the question assistant, the voice page and the editor's "similar questions" panel all call into it.

## Where it fits

Third layer of `backend/exams/`, next to `accounts`. It may import `core` and `store` (and `config.system_config`), nothing above. It is used by `catalog` and `questions` (similarity search and the embedding refresh after saves), `imports` (PDF pipeline, bulk matching, picture reading), `assistants` (helper and voice), `management` commands (`embed_questions`, `convert_images`) and the importer. The `prompts/` folder holds the prompt texts; it has no README because a test requires every file there to be a prompt.

## Files

| File                 | What it does                                                                                                                                                                                                                                                                                                                  |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `connection.py`      | The server of one use (`pdf`, `assistant`, `embeddings`): the global `MODEL_*` settings overlaid with that use's own `MODEL_<USE>_ENDPOINT`, `_API_KEY` and `_PROVIDER` (`for_use`), and the deployment name of the use (`deployment_for`). A key of its own turns off Entra auth for that use.                               |
| `endpoint.py`        | Where a model request goes: the Foundry URLs (deployment in the path, api-version) or, with `MODEL_PROVIDER=openai`, `<base>/chat/completions` and `<base>/embeddings` with the model in the body, a `system` role and no reasoning effort.                                                                                   |
| `auth.py`            | Headers of the model calls: with `MODEL_PROVIDER=openai` a bearer key; otherwise the API key, or with `FOUNDRY_AUTH=entra` a bearer token of the running identity (managed identity or agent identity) for the Cognitive Services scope.                                                                                      |
| `budget.py`          | The monthly cost control of the model resource: `is_budget_block` recognises its 429 (header `x-ms-budget-cause: budget_exceeded` or the text "Budget exceeded for cost control"), `BudgetExhausted` carries the message with the next reset date, `last_reset` and `next_reset` compute the reset from `[budget] reset_day`. |
| `backoff.py`         | `with_jitter(wait, cap)`: adds up to half the wait at random to a retry wait (never shortens it), so parallel callers throttled together do not retry together; used by `retry.py`.                                                                                                                                           |
| `retry.py`           | `post_json`: one POST that retries HTTP 429, 5xx and connection failures with the server's `Retry-After` or a base wait plus jitter, except a cost-control 429, which raises `BudgetExhausted` at once; used by `llm.py` and `foundry.py`.                                                                                    |
| `tracing.py`         | `span(name, **attributes)` and `record_usage`: OpenTelemetry spans that do nothing where the package is not installed (only the import agent image has it); `llm.chat` uses it for the model call with token counts.                                                                                                          |
| `embeddings.py`      | Stores and refreshes the two vectors per question, queues refreshes after a save, reports coverage, and `search` for the questions most like a draft.                                                                                                                                                                         |
| `foundry.py`         | Stdlib client for the embeddings endpoint (batches of 64, retries on 429 and 5xx, a local fake embedder).                                                                                                                                                                                                                     |
| `image_text.py`      | Turns pictures that are only a table, code or text into Markdown, for existing exams (`run`, `revert_question`) and for the pictures of an uploaded file (`read_pictures`).                                                                                                                                                   |
| `llm.py`             | Chat client: strict JSON-schema answers, images, worked examples as earlier turns, retries, a token pacer shared by the process, token counts, a fake mode for tests; `chat_retry` (ask again, keep the last error) and `chat_listing` (a batch as "[n] text" paragraphs).                                                    |
| `links.py`           | `link_location(link)`: the container and blob name an image link (media, uploads or import) points to.                                                                                                                                                                                                                        |
| `repair.py`          | `repair_request(answer, problems)`: the message that sends a model its own answer back to be fixed.                                                                                                                                                                                                                           |
| `prompt_text.py`     | `prompt(name)` reads `prompts/<name>.md` once and caches it.                                                                                                                                                                                                                                                                  |
| `schema.py`          | Helpers for strict JSON schemas: `strict(properties)` (all keys required, no extras), `array_of` and the `STR`, `INT` and `BOOL` types.                                                                                                                                                                                       |
| `similarity_text.py` | Builds the cleaned text a question is compared by, and its hash (the text pieces themselves live in `store/question_text.py`).                                                                                                                                                                                                |
| `prompts/`           | The model prompts as Markdown files (listed below).                                                                                                                                                                                                                                                                           |

## How it works

- **Models and deployments.** Calls name a deployment through Django settings, which read environment variables:

  | Deployment                           | Setting (default)                            | Used for                                                                                                                                                                                                     |
  | ------------------------------------ | -------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
  | Terra, the "pdf" deployment          | `FOUNDRY_PDF_DEPLOYMENT` (`pdf`)             | PDF window extraction, the converter that turns extracted questions into editor shapes, picture to Markdown, and the area sorting of an import; it is also what `llm.chat` uses when no deployment is passed |
  | Luna, the "assistant" deployment     | `FOUNDRY_ASSISTANT_DEPLOYMENT` (`assistant`) | the PDF answer lookup, the question assistant, the voice page                                                                                                                                                |
  | Embeddings, `text-embedding-3-small` | `FOUNDRY_EMBEDDINGS_DEPLOYMENT` (empty)      | the two vectors per question                                                                                                                                                                                 |

  `MODEL_PROVIDER` is `foundry` (default) or `openai`; with `openai`, `MODEL_ENDPOINT` is the base URL of any OpenAI-compatible server (OpenAI, OpenRouter, Ollama, an Azure `/openai/v1` endpoint), `MODEL_API_KEY` the bearer key (optional for a local server) and `MODEL_NAME` the chat model for every use (the two deployment variables override it).

  Each use can have its own server: `MODEL_PDF_ENDPOINT`, `MODEL_PDF_API_KEY` and `MODEL_PDF_PROVIDER` (likewise for `ASSISTANT` and `EMBEDDINGS`); what is empty comes from the global settings, so a PDF reader on one provider and the assistants on another each use their own key. `llm.chat(..., use="pdf" or "assistant")` picks the server and the default deployment; the token pacer is shared by all uses.
  `FOUNDRY_ENDPOINT` and `FOUNDRY_API_KEY` give the account (`FOUNDRY_AUTH=entra` signs with the running identity instead; a `MODEL_<name>` variable overrides its `FOUNDRY_<name>` twin). On Azure, `MODEL_PROVIDER=external` in `deployment/azure/.env` sets these variables for the API and the jobs from an external provider instead of the Foundry resource. An empty endpoint switches the features off. `FOUNDRY_ENDPOINT=fake` is for local runs and tests: embeddings become a hashed bag of words, and chat calls go to `llm.FAKE_HANDLER`, a function a test sets (without one the call raises `LlmError`).

```mermaid
flowchart TB
    callers["Importer, assistants, voice, similar-questions panel"] --> chat["llm.chat"]
    callers --> emb["embeddings.search and refresh"]
    chat --> pace["Pacer: tokens per minute"]
    pace --> post["retry.post_json: retry 429, 5xx and connection errors"]
    emb --> fnd["foundry.py"]
    fnd --> post
    post --> model["Hosted model endpoint"]
    chat -.->|"FOUNDRY_ENDPOINT=fake"| fake["llm.FAKE_HANDLER"]
    fnd -.->|"FOUNDRY_ENDPOINT=fake"| bag["Hashed bag of words"]
```

- **Chat.** `llm.chat(system, parts, schema, deployment, effort, max_output, shots)` posts (URL by `endpoint.chat_url`; Foundry: `<endpoint>/openai/deployments/<deployment>/chat/completions`) with `response_format` set to a strict JSON schema and returns `(answer, Usage)`. Parts are text or base64 images (`text_part`, `image_part`). `shots` are worked examples sent as earlier user and assistant turns. A `Pacer` keeps the estimated tokens of the last minute under `FOUNDRY_CHAT_TOKENS_PER_MINUTE` (default from `[llm]` in `system.toml`). It retries 429 and 5xx up to 5 times, honouring `Retry-After` up to 60 s; a cut-off answer (`finish_reason: length`) or unreadable JSON raises `LlmError`. A Static Web App cuts any request at 45 s, so callers on a request path (helper, voice) pass fewer attempts and a shorter timeout.
- **Prompts.** `prompts/` holds: `extract_system` and `extract_examples` (one PDF window to questions), `answer_lookup_system` (a choice question with no answer found), `area_sort_system` (sort questions into the areas the uploader listed), `completeness_system` (flag questions with a severe defect before they are added), `panel_rescue_system` (pick the case study or scenario a flagged question depends on), `convert_system` and `convert_rescue_note` (extracted question to one of the six editor shapes; the question assistant reuses `convert_system` and adds `question_helper_rules`), `image_text_system` (pictures to Markdown), `voice_prompt` (the voice page; read directly by the voice module, not through `prompt()`).
- **Embeddings.** Each question has two unit vectors in table `embeddings` (full cleaned text, and the stem alone), stored as packed float32 with the text hash and model name. `similarity_text` keeps stem, choices, statements, dropdown labels and options, items, slot labels, template and the answer of a reveal question; it never uses the explanation or the case study. Markdown, URLs, tags, special characters, case and line breaks are removed, answers are sorted, and known exam-practice boilerplate is stripped. A hash that differs from the stored one marks a vector stale.
- **Refreshing.** `refresh_later` only queues `{action: embed, exam, number}` on the import queue (the worker calls `refresh_queued`); with no queue it embeds at once. Failures are logged, never fail a save. `refresh_exam` embeds what `coverage` finds missing or stale in batches, falling back to one by one. Bulk jobs use it instead of queueing a message per question, because queue messages are handled in order.
- **Search.** `search(exam, type, stem, ...)` embeds the draft (stem only, or full and stem when it has answers), compares with the vectors of the same case study or scenario or among standalone questions (retired included), and returns up to `max_results` scores at or above `SIMILARITY_THRESHOLD` (0.85, calibrated on real vectors so that known duplicate pairs score above it).
- **Pictures to Markdown.** One model call per picture, cached by image content in `imports/imagetext/results/<sha1>.json`. A result is used only when convertible, kind table, code or text, confidence at least 0.9, at most 8,000 characters, and tables with equal row widths; screenshots with controls, diagrams, charts and photos stay pictures. `run` keeps a question's Verified status, skips one saved meanwhile, stores originals under `imports/imagetext/originals/` for `revert_question`, bumps the exam version and leaves the vectors to be refreshed later. `read_pictures` does the same for an uploaded file before matching.

**Monthly budget.** The Foundry resource carries a cost control; when it is used up, model calls answer 429 with `x-ms-budget-cause: budget_exceeded`. `post_json` raises `BudgetExhausted` without retrying. The chat client raises it as is, so the stages that tolerate a failed model call (`except LlmError`) do not swallow it and the import fails; the embeddings client raises `EmbeddingBudgetExhausted`, a subclass of `EmbeddingUnavailable`, so saving a question still works without a vector. The API answers it with 503 and the message (`core/exceptions.py`). The verifier agent stores the budget note (`CHECK_NOTE`) on a stopped check. The reset day is `[budget] reset_day` in `system.toml`; `resume_budget_jobs` then resumes imports and checks and embeds what is missing.

## Interfaces

- Environment: `MODEL_PROVIDER`, `MODEL_NAME`, `FOUNDRY_ENDPOINT`, `FOUNDRY_API_KEY`, `FOUNDRY_AUTH`, `FOUNDRY_EMBEDDINGS_DEPLOYMENT`, `FOUNDRY_PDF_DEPLOYMENT`, `FOUNDRY_ASSISTANT_DEPLOYMENT`, `FOUNDRY_CHAT_TOKENS_PER_MINUTE`, `SIMILARITY_THRESHOLD`, `SIMILARITY_STRONG`.
- `system.toml`: `[similarity]` (threshold 0.85, strong_threshold 0.93, min_query_chars, max_results, text_chars, embedding_batch) and `[llm]`.
- Table `embeddings` (partition exam, row question number); queue message `{action: embed, exam, number}` on `import-embed`.
- Errors: `LlmError` (chat) and `EmbeddingUnavailable` (embeddings).

## Tests

`backend/exams/tests/ai/`, offline (the fake endpoint and mocked HTTP). `test_deployments.py` checks which deployment each call site uses.

```
docker compose exec backend python manage.py test --parallel 4 exams.tests.ai
```
