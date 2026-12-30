# Assistants

## Purpose

Everything that lets an AI model talk to a person on the app's behalf: the question assistant in the editor and the import review, and the data layer that the MCP server (an assistant such as a chat app practising with a person) uses. The two parts share nothing but the practice and question data they read.

## Where it fits

Layer `assistants`, above `questions`, `practice` and `ai`, below `media`. It may import from `core`, `store`, `ai`, `accounts`, `catalog`, `questions` and `practice`. `urls.py` imports it, and so does the separate [MCP server](../../mcp_server/README.md) package, which may use this area's `mcp_data`.

## Files

| File         | What it does                                                                                                                |
| ------------ | --------------------------------------------------------------------------------------------------------------------------- |
| `history.py` | `is_chat_turn`: one `{role, content}` turn of a conversation as the pages send it (used by the question helper). |
| `urls.py`    | Routes of the two parts: `auth/assistants/`, `helper/turn/` and `exams/<slug>/helper/turn/`.               |

The sub-folders have their own READMEs: [mcp_data](mcp_data/README.md) (the data layer for assistants)) and [question_helper](question_helper/README.md) (the question assistant).

## How it works

```mermaid
flowchart LR
    helper["question_helper"] --> llm["ai/llm.chat"]
    mcp["mcp_server"] --> data["mcp_data/service.py"]
    data --> store[("store: questions, progress")]
```

- The question assistant calls the hosted chat model through `ai/llm.chat` with the deployment named by `FOUNDRY_ASSISTANT_DEPLOYMENT` (default `assistant`). Without `FOUNDRY_ENDPOINT` the call fails with a model error that the views turn into a 503 or 502; `FOUNDRY_ENDPOINT=fake` uses a test handler.
- The prompts live in `backend/exams/ai/prompts/` (`question_helper_rules.md` and the PDF converter's `convert_system.md`, which the question assistant reuses).
- It is stateless: the browser sends the conversation with every message, the server keeps no session.
- The MCP server reads and grades through one set of operations (`mcp_data/service.py`: list exams, overview, next question, check answer), so an assistant's answer is graded and saved like any other.
- A whole request must finish within 45 seconds, because a gateway in front of the API may cut longer requests; the model timeouts in `system.toml` are chosen for that.

## Interfaces

- `GET /api/auth/assistants/` and `DELETE /api/auth/assistants/<client_id>/`: the assistants a person connected to the MCP server, and disconnecting one.
- `POST /api/exams/<slug>/helper/turn/` and `POST /api/helper/turn/`: one message to the question assistant.
- Settings in `backend/config/system.toml`: `[helper]`, `[assistant]`. Environment: `FOUNDRY_ENDPOINT`, `FOUNDRY_API_KEY`, `FOUNDRY_ASSISTANT_DEPLOYMENT`, `MCP_PUBLIC_URL`.

## Tests

`backend/exams/tests/assistants/` (`test_question_helper.py`, `test_assistant.py`, `test_mcp_server.py`; the MCP tests need the `mcp` package, which the dev image installs). Run `docker compose exec backend python manage.py test exams.tests.assistants --parallel 4`.
