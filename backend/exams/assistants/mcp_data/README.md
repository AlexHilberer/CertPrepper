# MCP data

## Purpose

The data layer behind the assistants that practise with a person (the MCP server): which exams exist, how far the person is, the next question as plain speakable text, and grading of a free-form answer. It also holds the endpoints that list and remove the assistants a person connected.

## Where it fits

Part of layer `assistants`. It imports from `core` (`text.plain_text`), `store`, `accounts`-level users through the request, `questions` (`schema.convert.is_ordering`) and `practice` (`service.is_tracking`). It is used by the separate `mcp_server` package.

## Files

| File | What it does |
|------|--------------|
| `service.py` | The four operations: `list_exams`, `overview`, `next_question`, `check_answer` (plus `repeat_question`), and the signed question tokens. |
| `present.py` | `present`: a question as an assistant gets it (clean text, pictures listed, `how_to_answer`), never with the answer or explanation. |
| `grade.py` | `grade`: leniently checks an answer of any shape against the correct one. |
| `connections.py` | `GET/DELETE /api/auth/assistants/`: the connected assistants of the signed-in person. |

## How it works

**Practisable questions** are verified, not retired and not of the reveal-only kind (`answer_reveal` cannot be graded). Retired exams do not exist for an assistant. An exam is found by slug or code, ignoring case.

**One question at a time.** `next_question(user, exam, areas, focus)` returns one random question: `focus` is `unanswered` (default), `mistakes` (answered but not fully right) or `any`; `areas` limits it by name. It avoids repeating the last question answered. When nothing is left it returns `{finished: true, message}` with a hint. The presented question carries a `question_token`.

**Tokens.** `question_token` is a Django-signed value `{user id, exam slug, number}` (salt `assistant-question`, valid for 6 hours) so a later `check_answer` needs no server session and cannot be used by another person. A bad, expired or foreign token, or a question that was deleted or retired meanwhile, gives an `AssistantError` with a plain-words message.

**Presenting.** `present` turns Markdown into plain text, lists pictures separately (the question is told that "a picture cannot be read aloud"), marks blanks as `[blank id]`, truncates a case study or scenario to 4,000 characters, and labels the answer kind (`multiple_choice_single`, `multiple_choice_multiple`, `dropdown`, `drag_drop`, `ordering`, `statements`).

**Grading.** `grade` accepts answers as a list, a mapping by id, label or 1-based number, a one-key wrapper (`{"choices": [...]}`), letters (`"AB"`), or the text of a choice; comparison ignores case, Markdown and extra spaces. A choice question is right only if the set of letters matches exactly; other types count correct parts. `check_answer` saves the result as progress when the person's `track_progress` preference is on (without a stored answer) and returns the correct answers and up to 2,500 characters of explanation.

`overview` and `next_question` scan the exam's light rows, so they are cheap; `list_exams` reads every exam each time. Progress written through an assistant never stores the given answer (`forget_response=True`).

**Connections.** A connection is the newest unexpired refresh token per OAuth client in the token vault; `DELETE` removes every token of that client for the person. `GET` also returns the MCP URL (`MCP_PUBLIC_URL` + `/mcp`).

## Interfaces

- `GET /api/auth/assistants/` returns `{url, connections: [{id, name, connected_at}]}`; `DELETE /api/auth/assistants/<client_id>/` answers 204 or 404.
- Python: `service.list_exams`, `overview`, `next_question`, `check_answer`, `repeat_question`, `AssistantError`.
- Settings: `[assistant]` in `system.toml` (token lifetimes, `max_pictures`, `max_picture_kb`; read by the MCP server) and `MCP_PUBLIC_URL`.

## Tests

`backend/exams/tests/assistants/test_assistant.py` and `test_mcp_server.py`. Run `docker compose exec backend python manage.py test exams.tests.assistants --parallel 4`.
