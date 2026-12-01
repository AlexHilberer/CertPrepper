# Documentation

How the documentation is organised: where to start, what each page covers, and the rules every folder README follows.

## Reading paths

| If you want to | Read |
|---|---|
| Understand what the project is and run it | [`../README.md`](../README.md) |
| See how the pieces fit together, with diagrams | [`architecture.md`](architecture.md) |
| Know why it is built this way | [`design-decisions.md`](design-decisions.md) |
| Run it on my own machine | [`../deployment/local/README.md`](../deployment/local/README.md) |
| Deploy it or move it to another subscription | [`../deployment/azure/README.md`](../deployment/azure/README.md), [`../deployment/azure/terraform/README.md`](../deployment/azure/terraform/README.md) |
| Back up, check or restore the data | [`runbook-recovery.md`](runbook-recovery.md) |
| Work on the API | [`../backend/README.md`](../backend/README.md) |
| Work on the web app | [`../frontend/README.md`](../frontend/README.md) |

## How a folder README is written

Every folder with code has a README for a reader who has never seen the repository. Sections, in this order (those that do not apply are left out):

1. `## Purpose`: what the folder is for, in one paragraph.
2. `## Where it fits`: its layer, what it may import and what imports it.
3. `## Files`: a table `| File | What it does |` with one row for every source file. The first column holds the bare file name; a sub-folder without its own README is listed with a trailing slash. `check_readmes.py` fails when a file is missing or a listed name does not exist.
4. `## How it works`: the main flows and rules, and why they are as they are; a Mermaid diagram where a flow is hard to follow in words.
5. `## Interfaces`: endpoints, tables, containers, queue messages, settings and environment variables the folder owns.
6. `## Tests`: where they are and the command that runs them.

READMEs describe the current state only, in 40 to 150 lines of plain English. A folder whose files the code scans (`backend/exams/ai/prompts`, the data folders) is described in its parent's README.

Check them after changing files: `python3 docs/check_readmes.py`.

## Pages

- [`architecture.md`](architecture.md): the system, its data, sign-in, import, verification, backup and deployment as diagrams.
- [`design-decisions.md`](design-decisions.md): the decisions behind the design, with reasons and trade-offs.
- [`runbook-recovery.md`](runbook-recovery.md): what is backed up and how to restore a new instance, the bank only, or one exam.

## Index of folder READMEs

### Backend

| Folder | What it is |
|---|---|
| [`backend/`](../backend/README.md) | The Django REST API: JSON only, with all data in Azure Table, Blob and Queue storage. |
| [`backend/config/`](../backend/config/README.md) | `system.toml` is the one documented file that holds every tunable limit and threshold of the system (similarity, duplicates, PDF reading, imports, exam mode, pagination and so on). |
| [`backend/exams/`](../backend/exams/README.md) | The Django application: one package per area with a fixed direction of dependencies, plus management commands, backup tooling and tests. |
| [`backend/exams/accounts/`](../backend/exams/accounts/README.md) | Stores users in the `users` table, supports four sign-in modes and a service token for the PDF workers, keeps per-user preferences, provides the user administration endpoints and defines the permission helpers used by the views of all areas above it. |
| [`backend/exams/admin_api/`](../backend/exams/admin_api/README.md) | Serves overall statistics, an activity log of what people did and the backup endpoints. |
| [`backend/exams/ai/`](../backend/exams/ai/README.md) | Everything that talks to the hosted models: the chat client with strict JSON answers, the embeddings client, duplicate detection by meaning, the conversion of text-only pictures to Markdown, and the loader for the prompt files. |
| [`backend/exams/assistants/`](../backend/exams/assistants/README.md) | Everything that lets an AI model talk to a person on the app's behalf: the question assistant in the editor and the import review, the voice practice prototype, and the data layer that the MCP server (an assistant such as a chat app practising with a person) uses. |
| [`backend/exams/assistants/mcp_data/`](../backend/exams/assistants/mcp_data/README.md) | The data layer behind the assistants that practise with a person (the MCP server and the voice page): which exams exist, how far the person is, the next question as plain speakable text, and grading of a free-form answer. |
| [`backend/exams/assistants/question_helper/`](../backend/exams/assistants/question_helper/README.md) | An assistant for the question editor and the import review: a person describes a question or pastes pictures of it, and the model proposes the question as the editor's draft. |
| [`backend/exams/assistants/voice/`](../backend/exams/assistants/voice/README.md) | A prototype of practising by voice: the page listens (browser speech recognition), the server picks a question, understands what was said, grades the answer and says what comes next, and the page speaks it. |
| [`backend/exams/backup/`](../backend/exams/backup/README.md) | Backs up all of the app's data into one zip archive per backup and restores it into a fresh system: the Table Storage tables as Parquet files, the pictures as they are, and a manifest that lets a restore verify what it read. |
| [`backend/exams/catalog/`](../backend/exams/catalog/README.md) | Serves the provider and exam lists, the exam detail with its counts, the admin endpoints that create and edit providers and exams, the provider levels and the area editor of an exam. |
| [`backend/exams/core/`](../backend/exams/core/README.md) | Provides request input helpers, the exception types and the API error handler, image rules, the page envelope for lists, Markdown to plain text, and the removal of exam-practice boilerplate from question text. |
| [`backend/exams/exports/`](../backend/exams/exports/README.md) | The API side of PDF export: Learners download pre-built PDFs of an exam (questions only, with solutions, with solutions and explanations); this package decides which PDFs an exam offers, tracks their state, and queues builds for the PDF worker. |
| [`backend/exams/imports/`](../backend/exams/imports/README.md) | Bulk import of questions from PDF or ZIP uploads: reading, checking, duplicate matching, review and commit. |
| [`backend/exams/imports/formats/`](../backend/exams/imports/formats/README.md) | Opens an upload safely (size limits, no path tricks), finds and checks the pictures, and translates the questions of the JSON document into the submissions the question editor sends, with every problem reported under the path used in the user's own file. |
| [`backend/exams/imports/jobs/`](../backend/exams/imports/jobs/README.md) | Holds the REST views that create, start, review, commit and delete an import job, the rules about who may see and run it, and the worker functions that do the slow steps (process a document, apply bulk decisions, add the accepted questions, purge a deleted job). |
| [`backend/exams/imports/matching/`](../backend/exams/imports/matching/README.md) | Tells the reviewer of an import how each candidate relates to what the exam already has: the closest existing questions (by meaning and by answer text), candidates that repeat an earlier candidate of the same file, case studies and scenarios the exam already holds, and a preview of the candidate in the shape the question card renders. |
| [`backend/exams/imports/pdf/`](../backend/exams/imports/pdf/README.md) | Reads a PDF exam dump into candidate questions with a windowed, picture-aware model pipeline. |
| [`backend/exams/management/`](../backend/exams/management/README.md) | The commands start a local stack (storage, users, first import), re-import and patch question data, run the import worker, backfill AI results, print reports and make backups. |
| [`backend/exams/media/`](../backend/exams/media/README.md) | Uploads pictures for questions and logos, remembers where a cropped picture was cut from, and streams stored files (question pictures, uploads, import pictures and page renders, PDFs) back to the browser. |
| [`backend/exams/study/`](../backend/exams/study/README.md) | Builds an exam from the verified questions, stores per user and exam which questions were answered, how well and which answer was picked, and keeps the finished exam attempts. |
| [`backend/exams/questions/`](../backend/exams/questions/README.md) | Lets learners and maintainers work with questions: list and filter the questions of an exam, submit and edit them, run the maintainers' review (verify, problems, retire, delete), handle flags raised by learners, restore deleted items, manage the case studies and scenarios (panels) a question can belong to, keep the PDF source pages a reviewer needs and show likely duplicates in the editor. |
| [`backend/exams/questions/schema/`](../backend/exams/questions/schema/README.md) | Defines what a user uploads inside a ZIP (a JSON file plus optional pictures), what a model is asked to produce when it converts a PDF question, and the single adapter that translates between that format and the internal question the app stores. |
| [`backend/exams/store/`](../backend/exams/store/README.md) | The data layer: every read and write of Azure Table Storage, Blob Storage and Storage Queues goes through this package. |
| [`backend/exams/tests/`](../backend/exams/tests/README.md) | The tests run against a real storage emulator (Azurite), so they exercise the table, blob and queue code paths for real; the hosted AI models are replaced by fakes. |
| [`backend/mcp_server/`](../backend/mcp_server/README.md) | A server for the Model Context Protocol that lets an AI assistant (a chat app) practise certification questions with a person: list exams, show where they stand, read one question at a time, check the answer and save the progress as that person. |

### Frontend

| Folder | What it is |
|---|---|
| [`frontend/`](../frontend/README.md) | People practise certification exams, sit timed exam mode, review and edit questions, import question banks and administer the catalogue here. |
| [`frontend/src/`](../frontend/src/README.md) | `main.jsx` is the entry point. |
| [`frontend/src/app/`](../frontend/src/app/README.md) | `app/` wires the screens of `features/` together and owns no business logic. |
| [`frontend/src/assets/`](../frontend/src/assets/README.md) | Holds one SVG logo per certification provider so the catalogue can show it without an upload. |
| [`frontend/src/domain/`](../frontend/src/domain/README.md) | The question card with one renderer per question type, grading and scoring rules, flag and retire dialogs, the question check pieces, and the dialogs that create or delete exams and providers. |
| [`frontend/src/domain/check/`](../frontend/src/domain/check/README.md) | A check compares a question with the provider's documentation and returns a verdict. |
| [`frontend/src/features/cards/`](../frontend/src/features/cards/README.md) | The index card mode: one question at a time, drawn by Leitner box, with automatic grading and a session summary. |
| [`frontend/src/features/statistics/`](../frontend/src/features/statistics/README.md) | The study statistics page: results per mode and question, memory distribution, deleting records and managing tags. |
| [`frontend/src/domain/study/`](../frontend/src/domain/study/README.md) | The pieces every study mode shares: the filter menu, the Leitner box rules, the study record, the tag control and the card draw. |
| [`frontend/src/domain/exam/`](../frontend/src/domain/exam/README.md) | The pieces that more than one screen needs about an exam: scoring and the clock of exam mode, the exam in progress kept in the browser, the PDF export dialog, the area editor and its panel, the exam picker, and the dialogs that create a provider or an exam or ask for a typed confirmation before a deletion. |
| [`frontend/src/domain/question/`](../frontend/src/domain/question/README.md) | The pieces to show, answer, grade, flag and describe a single question: the card with its renderers, the grading rules, the drag and drop rules, flag and retire dialogs, the source pages of a PDF candidate, similar-question logic and the conversion between an editor draft and an API question. |
| [`frontend/src/testing/`](../frontend/src/testing/README.md) | Fakes that several test files share: a Map-backed Web Storage and a valid question draft. |
| [`frontend/src/features/account/`](../frontend/src/features/account/README.md) | The sign-in screen, and the Settings page with the colour theme, the practice defaults, a link to Exam maintenance, the assistants connected over MCP and an account summary. |
| [`frontend/src/features/admin/`](../frontend/src/features/admin/README.md) | The admin page, for people with the admin role: statistics, the activity log, the catalog (providers, exams, levels, areas), the PDF exports, the backups, users and roles, and the list of deleted items. |
| [`frontend/src/features/catalog/`](../frontend/src/features/catalog/README.md) | The browsing part of the app: the home page with the provider cards and the exam search, a provider's exam list grouped by level, and the landing page of one exam (progress, exam history, about text, question counts, areas, links into practice, exam mode, the editor and the PDF export). |
| [`frontend/src/features/editor/`](../frontend/src/features/editor/README.md) | The form with four numbered sections, a sticky side rail (live preview, similar-question check, assistant), a footer with the problem list and the save buttons, and the guards against losing work or adding a duplicate. |
| [`frontend/src/features/exam/`](../frontend/src/features/exam/README.md) | A timed mock exam for one exam: the person chooses how many questions and how much time, answers without feedback, may leave a scenario only once, and gets a score, a self-check for reveal questions and a result with the review of every question. |
| [`frontend/src/features/imports/`](../frontend/src/features/imports/README.md) | The screens for bulk import of questions: upload a PDF or a ZIP (the questions as JSON, optionally with pictures), choose the exam, wait while the server reads and compares the questions, review every candidate (accept, discard, edit, change its area), then add the accepted ones as Unverified questions. |
| [`frontend/src/features/practice/`](../frontend/src/features/practice/README.md) | The runner: a paged list of an exam's questions that the person answers and checks one by one, with filters, two independent shuffles, remembered answers, and flagging a faulty question. |
| [`frontend/src/features/question-form/`](../frontend/src/features/question-form/README.md) | The form building blocks that the question editor and the import review's candidate dialog share: the per-type answer editors, the numbered section card, option examples, the type switcher, the similar-question panel, the draft validation and the problem list. |
| [`frontend/src/features/question-form/assistant/`](../frontend/src/features/question-form/assistant/README.md) | The chat panel that helps a person write a question: paste or attach a screenshot, ask for changes, and the assistant's proposed question is applied to the form at once, with an Undo. |
| [`frontend/src/features/review/`](../frontend/src/features/review/README.md) | What people who maintain exams use, and what readers use to follow their own flags. |
| [`frontend/src/features/voice/`](../frontend/src/features/voice/README.md) | The page reads a question aloud, listens for the spoken answer, says whether it was right and goes on. |
| [`frontend/src/shared/`](../frontend/src/shared/README.md) | `shared/` is the bottom layer. |
| [`frontend/src/shared/hooks/`](../frontend/src/shared/hooks/README.md) | The hooks keep screens short. |
| [`frontend/src/shared/lib/`](../frontend/src/shared/lib/README.md) | Keeping logic here makes it testable without a DOM; hooks and components are thin wrappers around it. |
| [`frontend/src/shared/session/`](../frontend/src/shared/session/README.md) | `session/` decides what the first screen is: the Entra sign-in, the loading screen or the app. |
| [`frontend/src/shared/ui/`](../frontend/src/shared/ui/README.md) | The components give every screen the same controls and accessibility behaviour. |
| [`frontend/src/styles/`](../frontend/src/styles/README.md) | One dark theme (terminal look) and one light theme (modern look) share the same markup and layout. |
| [`frontend/uicheck/`](../frontend/uicheck/README.md) | They catch what unit tests cannot: layout at phone width, dialogs that must scroll, dragging, optimistic updates with slow or failing requests, loading and sign-in behaviour, and screens that must look the same after a refactor. |

### PDF exporter

| Folder | What it is |
|---|---|
| [`exporter/`](../exporter/README.md) | A booklet holds the questions, optional solutions and explanations, and case studies and scenarios. |
| [`exporter/app/templates/`](../exporter/app/templates/README.md) | `document.tex.j2` is the whole document (preamble, styles, placement macros, title page, contents, sections, appendix). |

### Agents

| Folder | What it is |
|---|---|
| [`deployment/azure/agents/common/`](../deployment/azure/agents/common/README.md) | `host.py` contains what `import_agent` and `verify_agent` would otherwise repeat, so an agent's `main.py` has only its request model and its work function. |
| [`deployment/azure/agents/import_agent/`](../deployment/azure/agents/import_agent/README.md) | It processes import jobs, import commits and embedding requests, running the same code as the local import worker. |
| [`deployment/azure/agents/verify_agent/`](../deployment/azure/agents/verify_agent/README.md) | It checks questions against current Microsoft Learn documentation and stores a verdict with cited sources. |

### Deployment

| Folder | What it is |
|---|---|
| [`deployment/local/`](../deployment/local/README.md) | `deployment/local/` runs the whole product on one machine with Docker Compose: the same Django API, import worker, MCP server, PDF worker and React app as in Azure, with the Azurite storage emulator in place of Azure Storage and a username and password in place of Static Web Apps. |
| [`deployment/azure/`](../deployment/azure/README.md) | - `deploy.sh` builds images in the registry, applies the Terraform, uploads the API and the frontend, creates the hosted agents and loads the question bank. |
| [`deployment/azure/terraform/`](../deployment/azure/terraform/README.md) | One resource group, `rg-certprepper` by default, with no virtual network. |

