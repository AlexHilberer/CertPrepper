# PDF exporter worker

The exporter is a queue-driven worker that turns an exam into a PDF booklet: Jinja renders HTML, WeasyPrint lays it out.

## Purpose

A booklet holds the questions, optional solutions and explanations, and case studies and scenarios. The worker has no HTTP server: the site queues requests and serves the finished files, and users download PDFs that were built beforehand.

## Where it fits

A separate Python program next to the Django backend. It talks to the backend only through its API with a service token (`EXPORT_SERVICE_TOKEN`): it reads exam data, and takes queued requests, updates export records and stores PDFs through the `/api/export-service/` endpoints. It has no storage code and imports nothing from `backend/`.

It runs as the compose service `exporter` (`app.worker --forever`); `app.weekly` refreshes outdated PDFs and is started from the host's cron.

```mermaid
flowchart LR
  site["Site API"] -->|"request message"| queue[("export-requests queue")]
  weekly["weekly.py"] -->|"refresh outdated"| site
  queue --> worker["worker.py"]
  worker --> builder["builder.py: build_pdf"]
  builder --> fetch["fetch: exam, questions, images"]
  fetch -->|"API with service token"| site
  builder --> model["model: dicts per question"]
  model --> markup["markup: markdown to safe html"]
  model --> render["render: Jinja templates"]
  render --> pdf["pdf: WeasyPrint child process"]
  pdf --> store[("PDF and record, stored through the API")]
```

## Files

| File                   | What it does                                                                                                                                                       |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `Dockerfile`           | Local and test image: Python 3.12, Pango, poppler, Inter and JetBrains Mono, runtime and dev requirements; starts the worker with `--forever`. |
| `requirements.txt`     | Runtime packages: httpx, jinja2, markdown-it-py, nh3, pillow, pygments and weasyprint.                                                                                                                        |
| `requirements-dev.txt` | Test dependency (pytest).                                                                                                                                          |
| `app/`                 | The worker code (modules below); `app/templates/` has its own [README](app/templates/README.md).                                                                   |
| `tests/`               | pytest tests.                                                                                                                                                      |

## How it works

### Modules in `app/`

| Module          | Role                                                                                                                                                                                                                             |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `worker.py`     | Takes one queue message, marks the record `building`, builds the PDF, uploads it and writes `ready` or `failed`.                                                                                                                 |
| `weekly.py`     | Posts `{mode: "outdated", exam: slug}` to `/api/admin/exports/refresh/` for every exam (one retry each), which also removes that exam's PDFs with unverified questions built more than 30 days ago; exits 1 when an exam failed. |
| `builder.py`    | `build_pdf`: merges options with defaults, drives fetch, model, render and the PDF layout; derives the random-order seed from the options.                                                                                              |
| `fetch.py`      | API client: the exam, every page of questions (50 per page), image downloads (up to 3,000, 10 MB each), retries on 5xx.                                                                                                          |
| `markup.py`     | Markdown or HTML to safe HTML: markdown-it for markdown, Pygments for fenced code with a language, then nh3 keeps only harmless tags, our own image files and Pygments classes. |
| `model.py`      | Turns questions and panels into plain dicts for the templates.                                                                                                                                                                   |
| `render.py`     | Jinja environment, ordering by area or random seed, numbering, case study placement, filter summary, document render.                                                                                                            |
| `pdf.py`        | Writes `export.html` and runs `app.weasy` (WeasyPrint) in a child process with a 15 minute limit, a minimal environment and the lowest CPU and disk priority (`nice -n 19`, `ionice -c 3`); reports a timeout or a killed process. |
| `weasy.py`      | The child process: HTML to PDF, loading no file outside the working directory and nothing from the network. It sets `oom_score_adj` to 1000, so when memory runs out the kernel stops it before any other service. |
| `storage.py`    | Next request, record updates, PDF upload and acknowledgement through the export-service API.                                                                                                                                     |

### Request flow

- A message is `{exam, provider, key, options}`; `key` is the `sha1` of the normalised options, computed by the site. Options: `solutions`, `explanations`, `unverified`, `owner` (a username: verified questions plus the unverified ones that person created), `area`, `context`, `type`, `order` (`area` or `random`), `case_studies` and `scenarios` (`appendix` or `inline`). Only verified questions are fetched unless `unverified` is set; with `owner` the list is asked with `owner=<name>`. Before building, the worker asks the site for the record's fingerprint (`GET /api/admin/exports/<exam>/<key>/fingerprint/`).
- The record is the site's JSON document in the `exports` table (partition exam, row key `key`), spread over `d00`, `d01`, ... properties. `update_record` reads it, merges changes and writes with the ETag, retrying five times.
- `BackendError`, `RenderError` and `NoQuestions` become `failed` with the message (cut to 2,000 characters); any other error becomes "Unexpected error" and the detail goes to the log.
- A malformed message is dropped. A message is deleted after the record and PDF are stored. A message delivered more than 3 times is marked failed and dropped. The visibility timeout is 70 minutes, longer than the longest build (one layout run of up to 900 seconds).
- The PDF is stored as `<provider>/<exam>/<key>.pdf` in the `exports` container; the record keeps `source_version` (the fingerprint of what it shows, from the site), size and time.

### Isolation of content

- Question text goes through markdown-it and then nh3: scripts, event handlers, foreign tags, unknown classes and links with other schemes than http, https and mailto are removed. An image whose file was not downloaded becomes a placeholder, and the layout step may only read files in its working directory (`weasy.only_workdir_files`), never the network.
- Templates run with autoescape; only text that went through `markup.py` or `model.render_template` is marked safe.
- The layout child process receives a minimal environment, so the service token never reaches it.
- Page numbers, the contents and the "(page N)" pointers to appendix panels are CSS counters, so one run is enough. A question, its solution and an inline case study form one unit that stays on a page when it fits.

## Interfaces

| Item        | Value                                                                                         |
| ----------- | --------------------------------------------------------------------------------------------- |
| Environment | `BACKEND_URL` and `EXPORT_SERVICE_TOKEN` (required)                                           |
| Backend API | `/api/export-service/` (next message, done, record update, PDF upload) with the service token |
| Commands    | `python -m app.worker --once` or `--forever`; `python -m app.weekly`                          |

## Tests

`tests/` holds pytest tests for markup, rendering, fetching, errors, incomplete payloads, the weekly job and the worker. The worker and fetch tests answer through a mocked HTTP client, so they need no backend; the export tests lay out real documents and check the page text.

```bash
docker compose exec exporter pytest -q
```
