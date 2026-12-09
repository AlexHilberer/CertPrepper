# Question assistant (frontend)

The chat panel that helps a person write a question, applying the assistant's proposal to the form with an Undo.

## Purpose

The chat panel that helps a person write a question: paste or attach a screenshot, ask for changes, and the assistant's proposed question is applied to the form at once, with an Undo. Any signed-in user may use it. The conversation lives only in this browser.

## Where it fits

A sub-folder of `features/question-form`. It imports `shared/` (`api`, `analytics`, `Icon`) and `domain/question/draftConvert.js`. It is used by `features/editor` (a third tab, Assistant, in the editor rail; a footer chip opens it below 1100 px) and by `features/imports` (a panel inside the import review's `CandidateEditDialog`). The server side is `POST /api/exams/<slug>/helper/turn/`, or `POST /api/helper/turn/` for an import that creates a new exam and has no slug yet.

## Files

| File                   | What it does                                                                                                                                                                       |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `useQuestionHelper.js` | The hook: the session's messages, sending a turn (upload pictures, call the API, apply the proposal), the undo stack, clearing. Also `useNewSessionId` for a question being added. |
| `HelperPanel.jsx`      | The panel: message list, picture previews (at most 3 per message), text box, paste and drop, "Question updated" chip with Undo.                                                    |
| `helperApply.js`       | `applyProposal`: puts the proposed question into the draft and keeps the draft's case study or scenario and, when none is proposed, its area.                                      |
| `helperHistory.js`     | Browser storage of conversations (`certprepper.helper.<session key>`): 50 sessions, 14 days, 60 messages each; the history sent to the server (last 20 turns); `sessionKeyFor`.    |
| `usePasteImage.js`     | Page-level paste handler: a picture pasted while no text field has the focus goes to the assistant.                                                                                |
| `pasteTarget.js`       | Pure helpers: the image in a clipboard, whether an element takes text.                                                                                                             |

## How it works

- A session key says what is being worked on: `question:<id>` for an existing question, `import:<job>:<index>` for an import candidate, `new:<id>` for a question being added (the id is kept in `history.state`, so it is new for every visit and the same after a reload).
- `send` uploads each picture through `POST /api/uploads/`, then posts `{message, images: [upload links], draft, history}` plus, for a new exam in an import, `areas` and `exam_label`. The draft goes as the submission shape (`draftToSubmission`).
- The answer is `{reply, question|null, tokens}`. A returned question is applied with `applyProposal`; the draft before it is pushed on the undo stack and the reply message offers Undo. The server is stateless: one model call per turn on the `assistant` Foundry deployment (`gpt-6-luna` in Terraform), strict schema, the proposal checked and repaired once, the whole turn within 42 seconds so a proxy timeout does not cut it.
- A picture pasted outside a text field is sent at once (`usePasteImage`, in the editor and the import dialog); pasted into a Markdown field it is inserted there; into the assistant's box it is attached.
- The history sent to the server is text only, with "[attached n pictures]" notes in place of pictures.
- A picture with several questions on it (a PDF page) is worked on for the one question the person names, else the first.
- The composer is not a `<form>`, because the editor around it is one.

## Interfaces

Browser storage keys `certprepper.helper.*`. Analytics event `helper_turn` (picture count, whether the question changed, tokens). Server limits (`[helper]` in `backend/config/system.toml`): 20 history turns, 4,000 characters per message, 3 pictures, 20,000 characters of draft.

## Tests

Vitest tests next to the files: `helperApply.test.js`, `helperHistory.test.js`, `pasteTarget.test.js`. Run `docker compose exec frontend npm test`. The UI check `frontend/uicheck/run.sh helper` runs the panel with a stubbed model (paste, apply, undo, chat memory, sessions, import dialog, phone); `import_dialog` checks the dialog's layout.
