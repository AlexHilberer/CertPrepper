# Question assistant

## Purpose

An assistant for the question editor and the import review: a person describes a question or pastes pictures of it, and the model proposes the question as the editor's draft. Any signed-in user may use it, there is no usage limit, and a proposal is applied at once with an Undo in the browser.

## Where it fits

Part of layer `assistants`. It imports from `core`, `store` (the `uploads` container), `ai` (`llm`, prompts, strict-schema helpers), `catalog` (`load_exam`) and `questions` (`model_shapes`, `schema`). Only `assistants/urls.py` imports it.

## Files

| File       | What it does                                                                                                                                                                                          |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `turn.py`  | `turn`: builds the context (exam, areas, current draft as public-format JSON, conversation, message, pictures), calls the model, validates and repairs a proposal, converts it to the editor's shape. |
| `views.py` | `QuestionHelperTurn`: input checks, the stand-in exam for an import that creates a new exam, and the 503 on a model failure.                                                                          |

## How it works

1. The browser sends `{message, images, draft, history}`. `images` are links of pictures uploaded through the editor (`/api/uploads/...` only; the server reads them from the `uploads` container, checks the magic bytes and the 5 MB limit). `draft` is the editor's current content and goes to the model as a public-format question (`from_internal`); a blank draft is "(the draft is empty)".
2. One `llm.chat` call with the deployment `FOUNDRY_ASSISTANT_DEPLOYMENT`, strict schema `{reply, updates, area, keep_picture}`. The system prompt is the PDF converter's `convert_system.md` plus `question_helper_rules.md`; `updates` is a union of the six question shapes. Effort is `medium` with pictures and `low` without.
3. A proposal is checked with `questions.model_shapes.shape_problems`. If it fails and at least `min_repair_seconds` remain, the model gets its answer and the failed checks once and must fix exactly those. A proposal that still fails is dropped: the reply says what was wrong and nothing changes.
4. A valid proposal is converted with `to_internal(compact(...))`; the area name is matched to an area id (case-insensitive); `keep_picture` appends the pasted pictures to the question text as `![Exhibit](link)`.
5. The answer is `{reply, question | null, tokens}`.

The rules tell the model that when a picture holds several questions (a PDF page) it works on the one the person names, or the first, never several.

**Without an exam.** An import that creates a new exam has no slug yet, so the page uses `POST /api/helper/turn/` with `areas` (1 to 60 names, each up to 255 characters) and `exam_label`.

**Time.** All model calls of one turn share `total_seconds` (42, because a gateway may cut a request at 45 s); each call is one attempt with the remaining time as its timeout.

## Interfaces

- `POST /api/exams/<slug>/helper/turn/` and `POST /api/helper/turn/`, body `{message (max 4,000 characters), images (max 3 links), draft, history, areas?, exam_label?}`; either a message or a picture is required. A model failure is a 503 "The assistant could not answer right now".
- Settings `[helper]` in `system.toml`: `total_seconds`, `min_repair_seconds`, `max_history_turns` (20), `max_message_chars`, `max_history_chars`, `max_images`, `max_draft_chars`, `effort_with_pictures`, `effort_text`. Environment `FOUNDRY_ASSISTANT_DEPLOYMENT`.
- Frontend: the **Assistant** tab of the editor rail and the panel in the candidate edit dialog, under `frontend/src/features/question-form/assistant/`. The server keeps no conversation, so the page sends the history with every turn; it lives only in the browser (`localStorage`, 50 sessions, 14 days); sessions are keyed per new question, existing question or import candidate.

## Tests

`backend/exams/tests/assistants/test_question_helper.py` (a stubbed model). Run `docker compose exec backend python manage.py test exams.tests.assistants --parallel 4`.
