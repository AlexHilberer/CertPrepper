# CLAUDE.md

Working rules for AI agents. What the project is, how it is built and how to run it is in [`README.md`](README.md), and every folder explains itself in its own README (index: [`docs/README.md`](docs/README.md)).

Priority: explicit user instruction > this file > agent defaults.

## Project facts that cannot be guessed

- The product is called CertPrepper; the repository folder is `ExamPreparer`. The `X-Requested-With: CertPrepper` guard value, the file format name (`certprepper-questions/v2`), `CERTPREPPER_*` variables, browser storage keys and the names of deployed resources use this spelling, so renaming the product again would break stored data and signed-in sessions.
- This repository is cloud-neutral: PostgreSQL, folders and password sign-in by default, other platforms plug in through the dotted-path settings (`STORE_BACKEND`, `BLOB_BACKEND`, `QUEUE_BACKEND`, `AUTH_PROVIDER`, `MODEL_TOKEN_PROVIDER`, `MCP_IDENTITY`) and the frontend edition module (`VITE_EDITION`). It must contain no code or setup of one cloud, except the copied storage plug-ins in `sync/peer/` that the sync job needs. The Azure edition lives in `../Azure-CertPrepper`, which merges this repository (`upstream`) and adds the Azure plug-ins and deployment; features and fixes are made here first.
- `exam_questions/` holds files only; the database gets them through `ingest/run.sh` (inbox) or `ingest/run.sh --bank` (whole folder). The daily `sync/` job compares databases, so files must be imported before they can sync.
- Hosts may be serverless, so cold starts and requests can be slow. Fetch smartly: bundle requests (the overview endpoint), show one loader per page, load only what the screen shows (a few items at a time, not whole sets), cache and prefetch. Never push.

---

## Rules

Bias: caution over speed. For trivial tasks, use judgment.

### 1. Think before coding

- State your assumptions. If you are unsure, ask.
- If a request has several interpretations, list them. Don't pick one silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop, name what is confusing, and ask before writing code.

### 2. Simplicity

- Write the minimum code that solves the problem.
- No features, options, or configurability beyond what was asked.
- No abstractions for single-use code.
- No error handling for impossible cases.
- If it could be half the size, rewrite it. Test: would a senior engineer call this overcomplicated?
- Match the existing style, even if you would do it differently.

### 3. Verification

- Turn every task into a check you can run:
  - "Fix the bug" -> write a test that reproduces it, then make it pass.
  - "Add validation" -> write tests for invalid input, then make them pass.
  - "Refactor X" -> tests pass before and after.
- For multi-step tasks, state a short plan first:
  `1. <step> -> verify: <check>`
- Loop until every check passes. Only then commit.

### 4. Comments

- One short sentence max. No exceptions.
- Only where the code is not self-explanatory. Explain *why*, never *what*.
- No commented-out code, no TODOs, no history notes.
- Workarounds are the only place a comment is mandatory (see rule 7).

### 5. File length

- Soft limit: **~600 lines**. Exceeding it means refactor.
- One responsibility per file. Split by responsibility, not by line count.
- A file must be readable top to bottom without jumping around.

### 6. Documentation

- Update the README of a folder whenever you change its files, behaviour, interfaces or conventions, and the root README when commands or structure change. Run `python3 docs/check_readmes.py` afterwards.
- Delete outdated information. READMEs describe the current state, not history: no lists of known issues, failed attempts or planned work.
- Keep entries short. If a section grows too large, condense it.

### 7. Workarounds

- A workaround gets one comment line at its site that says why it exists:
  `// Workaround: <reason>`
- If the behaviour matters to users of the folder, describe it in the README as a present-tense fact ("X works like this because Y"), not as a problem.

### 8. Git

**Pushing**
- **Never push.** No `git push` in any form, no exceptions, even if a task seems to require it. Only the user pushes.

**When to commit**
- Commit only if a git repo exists (`git rev-parse --is-inside-work-tree`). Never run `git init`.
- Commit after each completed, working change: one logical change per commit, with tests passing.
- Stage specific files. No `git add -A` or `git add .` without checking `git status` first.
- Never commit secrets or build artifacts.
- Never commit a `.env` file. Variants such as `.env.example` may be committed. Staging `.env` is fine when needed, but unstage it with `git restore --staged <file>` before committing. Make sure `.gitignore` lists `.env`.

**Commit messages**
- One line, imperative mood, max 72 characters. Example: `Split auth service into token and session modules`
- Add a body only if the change can't be understood without one. The body is max 2 short lines.
- Never mention AI, Claude, agents, or any assisting tool. No `Co-Authored-By`, no `Generated with`, no `Claude-Session` trailers, no emoji signatures.

**Fixing mistakes**
- If a commit message mentions an AI tool anyway, undo it immediately:
  `git reset --soft HEAD~1`, then recommit with a clean message.
- Check with `git log -1 --format=%B` after every commit.
- If the `commit-msg` hook rejects a commit, rewrite the message. Never bypass the hook.
- Only rewrite your own unpushed commits. Never force anything, never use `--no-verify`, never rewrite history the user already has.

**Subagents**
- Subagents never commit. The main agent reviews their changes and commits.

---

## Subagents

- `comment-cleaner`: run it on changed files after edits. Its changes go in their own commit. 
- `file-refactorer`: run it when a file exceeds the line limit. One file per spawn. Update the READMEs of the folders it touched.
- `code-reviewer`: run it on your changes before every commit. Fix its "Must fix" findings first.
- `security-auditor`: run it when a change touches auth, input handling, file paths, subprocesses or network code.
- `debugger`: use it when a failure's cause isn't obvious after one look. Fix the cause; document behaviour users must know in the folder README.
- `test-writer`: use it when new or changed behavior lacks tests.
- `explorer`: use it for broad searches, so file dumps stay out of your context.
- Subagents never edit this file or the READMEs of other folders unless asked. You merge their reports.

---
