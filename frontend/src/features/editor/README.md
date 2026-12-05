# Question editor feature

The page where a question is added or edited, with a live preview, a duplicate check and an assistant.

## Purpose

The form with four numbered sections, a sticky side rail (live preview, similar-question check, assistant), a footer with the problem list and the save buttons, and the guards against losing work or adding a duplicate.

## Where it fits

A feature folder of the frontend. It imports `shared/`, `domain/` (`draftConvert`, `QuestionCard`, `similarity`, `QuestionPanel`, `questionTypes`) and, by the dependency rule's exception, `features/question-form` (the form parts and the assistant). No other feature imports it and it imports no other feature. Routes (declared in `app/App.jsx`), both rendering `QuestionEditor`:

| Route | Meaning |
|-------|---------|
| `/:providerSlug/:examSlug/new` | add a question |
| `/:providerSlug/:examSlug/questions/:questionId/edit` | edit; `?review=1` returns to Exam maintenance after saving |

The catalog landing page, the question cards of the practice feature and the review feature link here.

## Files

| File | What it does |
|------|--------------|
| `QuestionEditor.jsx` | The page: wires the hooks, renders `QuestionForm` (sections 1 to 3) plus the Attach case study or scenario card, the rail, the footer, the bottom sheet and the dialogs. Enter in a single-line field does not submit the form; saving is the footer button only. |
| `useQuestionEditor.js` | Loading the exam and the question, the draft, validation, the save flow (submit, update, save and verify), the unsaved-changes guard, the return URL. |
| `useSimilarQuestions.js` | Debounced (700 ms) call of the similar-question search for the draft, with states idle, checking, ready, unavailable, disabled. |
| `EditorRail.jsx` | The rail's tabs: Preview, Compare (with a count chip), Assistant. |
| `PreviewPane.jsx` | The draft rendered as a `QuestionCard`, with a Show answers switch. |
| `EditorFooter.jsx` | Sticky footer; the problem summary sits above it as a normal block. On phones it is two compact rows (chips that scroll sideways, then the buttons). Cancel, Submit for review (new) or Save (a maintainer's save verifies the question), and Save as unverified (for maintainers). |
| `ErrorSummary.jsx` | The problem count; a popover lists each problem and jumps to its field. |
| `DuplicateConfirm.jsx` | The confirmation shown once before saving when a very likely duplicate exists, with a view of that question. |
| `PanelPicker.jsx` | Attach no case study or scenario, an existing one, or write a new one. |
| `focusField.js` | Focuses a field by id and the first field with a problem. |
| `saveEdit.js` | `saveEdit`: update then verify, remembering the returned version so a retry after a failed verify is not refused. |
| `draftDirty.js` | `isDirty`: whether the draft differs from the loaded one. |

## How it works

```mermaid
flowchart LR
  draft[draft in useQuestionEditor] --> validate["validateDraft: live problems"]
  draft --> similar["useSimilarQuestions: Compare count"]
  draft --> preview[PreviewPane]
  draft --> save{Save}
  save -->|"new"| post["POST questions"]
  save -->|"edit"| patch["PATCH with If-Match"]
  patch -->|"Save and verify"| verify["POST verify with new version"]
```

- `useQuestionEditor` keeps `initial` and `draft`; `liveProblems` come from `validateDraft` while typing, shown as section status, and full errors appear after the first save attempt. Server errors are keyed by field path and mapped to the same fields.
- Saving a new question calls `POST /api/exams/<slug>/questions/` and lands on the exam page with a notice; it is Unverified until a maintainer verifies it. Editing sends `PATCH /api/questions/<id>/` with the question's `version` (an `If-Match` guard: a 409 means someone else changed it) and an edit by a maintainer verifies the question. Save as unverified then calls `POST /api/questions/<id>/unverify/` with the new version.
- The rail: at 1100 px and wider it sits beside the form (it widens while comparing); below that a footer chip opens it as a bottom sheet dialog.
- While typing, once the question text has at least 15 characters (and the case study is not a new one), the draft is compared with existing questions; a score at or above the strong threshold makes the Compare count red and asks once before saving.
- Section numbers: the editor's sections use the numbers given in `question-form/editorProblems.js`, which place each problem under its card.
- The assistant tab uses `useQuestionHelper` with session key `question:<id>` or `new:<id>`; `usePasteImage` sends a picture pasted outside text fields to it.
- `useLeaveWarning` warns about closing the tab with unsaved changes; Cancel asks before discarding.

## Interfaces

Calls `GET /api/exams/<slug>/`, `GET /api/questions/<id>/`, `POST /api/exams/<slug>/questions/`, `PATCH /api/questions/<id>/`, `POST /api/questions/<id>/verify/`, `POST /api/exams/<slug>/questions/similar/`, `POST /api/uploads/` (pictures in Markdown fields). Analytics events: `question_submitted`, `question_edited`.

## Tests

Vitest tests next to the files: `draftDirty.test.js`, `saveEdit.test.js`; the form logic is tested in `features/question-form` and `domain/question`. Run `docker compose exec frontend npm test`. UI checks (`frontend/uicheck/run.sh <name>`, backend with `AUTH_MODE=local`): `editor` (layout, tooltips, option examples), `helper` (assistant), `crop` and `format` (picture crop and formatting buttons in text fields), `mobile`.
