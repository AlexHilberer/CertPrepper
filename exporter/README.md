# PDF exporter worker

The exporter is a queue-driven worker that turns an exam into a PDF booklet with pandoc and LuaLaTeX.

## Purpose

A booklet holds the questions, optional solutions and explanations, and case studies and scenarios. The worker has no HTTP server: the site queues requests and serves the finished files, and users download PDFs that were built beforehand.

## Where it fits

A separate Python program next to the Django backend. It talks to the backend only through its API with a service token (`EXPORT_SERVICE_TOKEN`): it reads exam data, and takes queued requests, updates export records and stores PDFs through the `/api/export-service/` endpoints. It has no storage code and imports nothing from `backend/`.

Locally it is the compose service `exporter` (`app.worker --forever`). In Azure it is a Container Apps job started by a queue message (`app.worker --once`) plus a weekly job (`app.weekly`); see the Azure edition.

```mermaid
flowchart LR
  site["Site API"] -->|"request message"| queue[("export-requests queue")]
  weekly["weekly.py"] -->|"refresh outdated"| site
  queue --> worker["worker.py"]
  worker --> builder["builder.py: build_pdf"]
  builder --> fetch["fetch: exam, questions, images"]
  fetch -->|"API with service token"| site
  builder --> convert["convert: pandoc to LaTeX"]
  convert --> model["model: dicts per question"]
  model --> render["render: Jinja templates"]
  render --> compile["compile: LuaLaTeX twice"]
  compile --> store[("exports container and table record")]
```

## Files

| File                   | What it does                                                                                                                                                       |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `Dockerfile`           | Local and test image: Python 3.12, TeX Live LuaLaTeX, pandoc, poppler, Inter and JetBrains Mono, runtime and dev requirements; starts the worker with `--forever`. |
| `requirements.txt`     | Runtime packages: httpx, jinja2 and pillow.                                                                                                                        |
| `requirements-dev.txt` | Test dependency (pytest).                                                                                                                                          |
| `app/`                 | The worker code (modules below); `app/templates/` has its own [README](app/templates/README.md).                                                                   |
| `tests/`               | pytest tests.                                                                                                                                                      |

## How it works

### Modules in `app/`

| Module          | Role                                                                                                                                                                                                                             |
| --------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `worker.py`     | Takes one queue message, marks the record `building`, builds the PDF, uploads it and writes `ready` or `failed`.                                                                                                                 |
| `weekly.py`     | Posts `{mode: "outdated", exam: slug}` to `/api/admin/exports/refresh/` for every exam (one retry each), which also removes that exam's PDFs with unverified questions built more than 30 days ago; exits 1 when an exam failed. |
| `builder.py`    | `build_pdf`: merges options with defaults, drives fetch, model, render and compile; derives the random-order seed from the options.                                                                                              |
| `fetch.py`      | API client: the exam, every page of questions (50 per page), image downloads (up to 3,000, 10 MB each), retries on 5xx.                                                                                                          |
| `convert.py`    | Markdown or HTML to LaTeX with one pandoc run per kind; `tidy` adapts the output.                                                                                                                                                |
| `fragments.lua` | pandoc filter: wraps each fragment in markers, adds break points in long words and code, handles `<u>`.                                                                                                                          |
| `latex.py`      | `latex_escape`, `breakable_escape`, `code_block` and `tilde_indent` for plain text that goes into TeX.                                                                                                                           |
| `model.py`      | Turns questions and panels into plain dicts for the templates.                                                                                                                                                                   |
| `render.py`     | Jinja environment, ordering by area or random seed, numbering, case study placement, filter summary, document render.                                                                                                            |
| `compile.py`    | Runs `lualatex` twice in a temporary directory with a minimal environment; summarises the first LaTeX error.                                                                                                                     |
| `storage.py`    | Next request, record updates, PDF upload and acknowledgement through the export-service API.                                                                                                                                     |

### Request flow

- A message is `{exam, provider, key, options}`; `key` is the `sha1` of the normalised options, computed by the site. Options: `solutions`, `explanations`, `unverified`, `owner` (a username: verified questions plus the unverified ones that person created), `area`, `context`, `type`, `order` (`area` or `random`), `case_studies` and `scenarios` (`appendix` or `inline`). Only verified questions are fetched unless `unverified` is set; with `owner` the list is asked with `owner=<name>`. Before building, the worker asks the site for the record's fingerprint (`GET /api/admin/exports/<exam>/<key>/fingerprint/`).
- The record is the site's JSON document in the `exports` table (partition exam, row key `key`), spread over `d00`, `d01`, ... properties. `update_record` reads it, merges changes and writes with the ETag, retrying five times.
- `BackendError`, `CompileError`, `ConvertError` and `NoQuestions` become `failed` with the message (cut to 2,000 characters); any other error becomes "Unexpected error" and the detail goes to the log.
- A malformed message is dropped. A message is deleted after the record and PDF are stored. A message delivered more than 3 times is marked failed and dropped. The visibility timeout is 70 minutes, longer than the longest build (pandoc 300 seconds plus two LuaLaTeX runs of up to 900 seconds).
- The PDF is stored as `<provider>/<exam>/<key>.pdf` in the `exports` container; the record keeps `source_version` (the fingerprint of what it shows, from the site), size and time.

### Isolation of content

- pandoc runs with `--sandbox`; an image whose file was not downloaded becomes a placeholder. Raw TeX and `$` math are disabled in pandoc, and every plain string is escaped, so content cannot inject LaTeX.
- The TeX and pandoc subprocesses receive a minimal environment, so the service token never reaches them. LuaLaTeX runs with `-no-shell-escape` and writes only inside the working directory (`openout_any=p`).
- Question bodies are captured and typeset twice, so there is no verbatim; code is typeset in the `codetext` box.
- The first LuaLaTeX run uses `-draftmode` to collect page references and writes no PDF; the second run writes it.

## Interfaces

| Item        | Value                                                                                             |
| ----------- | ------------------------------------------------------------------------------------------------- |
| Environment | `BACKEND_URL` and `EXPORT_SERVICE_TOKEN` (required)                                               |
| Storage     | Queue `export-requests`, table `exports`, blob container `exports`, each with the optional prefix |
| Commands    | `python -m app.worker --once` or `--forever`; `python -m app.weekly`                              |

## Tests

`tests/` holds pytest tests for conversion, rendering, fetching, errors, incomplete payloads, the weekly job and the worker. The worker tests use Azurite for queue, table and blobs; the export tests run pandoc and LuaLaTeX and check the page layout. Run them with Azurite up:

```bash
docker compose up -d azurite
docker compose exec exporter pytest -q
```
