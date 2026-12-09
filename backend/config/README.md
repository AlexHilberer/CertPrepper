# config

The Django project configuration: settings read from environment variables, the root URL file, the WSGI entry point and `system.toml`.

## Purpose

`system.toml` is the one documented file that holds every tunable limit and threshold of the system (similarity, duplicates, PDF reading, imports, exam mode, pagination and so on). The rest of the folder wires Django to the environment.

## Where it fits

It is not part of the layers of [`../exams/`](../exams/README.md). `exams` modules read it (`from config.system_config import setting`; `core`, `store` and everything above may do so). It imports nothing from `exams` except by dotted name in settings (the middleware, the DRF handler and the authentication classes) and in `urls.py`, which includes `exams.urls`.

## Files

| File               | What it does                                                                            |
| ------------------ | --------------------------------------------------------------------------------------- |
| `settings.py`      | Django settings; reads the environment and refuses to start on missing required values. |
| `system.toml`      | The tunables, grouped in sections, each with a comment saying what it limits.           |
| `system_config.py` | `setting(section, key)`: reads `system.toml` once and applies environment overrides.    |
| `urls.py`          | Root URLs: everything is under `/api/` and delegated to `exams.urls`.                   |
| `wsgi.py`          | The WSGI application (`DJANGO_SETTINGS_MODULE=config.settings`).                        |

## How it works

```mermaid
flowchart LR
    Env["environment variable"] --> Setting["setting(section, key)"]
    Toml["system.toml"] --> Setting
    Setting --> Const["module constant, read once at import"]
```

- **Settings.** There is no relational database (`DATABASES = {}`); data lives in the configured table, blob and queue stores, users in a table, sessions in signed cookies. The only installed apps are `rest_framework` and `exams`. The middleware is Django's security, session, common and CSRF middleware, then `exams.accounts.identity.UserMiddleware`, then clickjacking protection. DRF answers JSON only, authenticates with `UserAuthentication`, uses `Anonymous` for unauthenticated users, requires `IsAuthenticated` by default and uses the error handler of `exams.core.exceptions`. With `DEBUG` off the session and CSRF cookies are secure-only and the proxy header `X-Forwarded-Proto` is trusted. `DATA_UPLOAD_MAX_MEMORY_SIZE` is 9 MB because upload pieces arrive as raw bodies of up to 8 MB.
- **Tunables.** `setting("pdf", "max_pages")` returns `[pdf] max_pages` of `system.toml`. The environment variable `CERTPREPPER_<SECTION>_<KEY>` (upper case, for example `CERTPREPPER_PDF_WINDOW_PAGES=10`) overrides it and is converted to the type of the value in the file; a bad value raises a `ValueError` naming the variable, an unknown section or key a `KeyError`. Modules call `setting` once at import time and keep the result in a constant, so a change needs a restart.
- **Sections of `system.toml`:** `similarity`, `duplicates`, `boilerplate`, `pdf`, `imports`, `helper`, `activity`, `exam_mode`, `cache`, `pagination`, `stats`, `llm`, `backup`, `budget`, `assistant`, `progress`, `flags`, `study`, `voice`. The file lists each key with a comment.
- **Direct overrides.** `SIMILARITY_THRESHOLD`, `SIMILARITY_STRONG` and `FOUNDRY_CHAT_TOKENS_PER_MINUTE` override a value directly, before the generic rule; their defaults still come from `system.toml`.
- **Start-up checks.** A missing `DJANGO_SECRET_KEY`, a missing `POSTGRES_DSN` while a PostgreSQL backend is chosen, an unknown `MODEL_PROVIDER` stops the process at import with `ImproperlyConfigured`.
- **New keys.** A key is added to `system.toml` and read with `setting(...)` in the same change; the consistency test fails on an unused or missing key.

## Interfaces

Environment variables read in `settings.py`:

| Variable                                                                                                                                                                                                                                       | Meaning                                                                                                                                                                                                                                       |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `DJANGO_SECRET_KEY`                                                                                                                                                                                                                            | Required.                                                                                                                                                                                                                                     |
| `DEBUG`                                                                                                                                                                                                                                        | `1` turns debug on; default off.                                                                                                                                                                                                              |
| `ALLOWED_HOSTS`                                                                                                                                                                                                                                | Comma separated; default `localhost,127.0.0.1,backend`.                                                                                                                                                                                       |
| `MODEL_PROVIDER`                                                                                                                                                                                                                               | `foundry` (default) or `openai` (any OpenAI-compatible server: `MODEL_ENDPOINT` is its base URL, `MODEL_API_KEY` the bearer key, `MODEL_NAME` the chat model for every use); anything else fails at start.                                    |
| `MODEL_ENDPOINT`, `MODEL_API_KEY`, `MODEL_AUTH`, `MODEL_EMBEDDINGS_DEPLOYMENT`, `MODEL_PDF_DEPLOYMENT`, `MODEL_ASSISTANT_DEPLOYMENT`, `MODEL_<USE>_ENDPOINT`, `MODEL_<USE>_API_KEY`, `MODEL_<USE>_PROVIDER` (`PDF`, `ASSISTANT`, `EMBEDDINGS`) | Win over the `FOUNDRY_*` variables of the same name; the import hosted agent uses them because Foundry reserves every `FOUNDRY_*` and `AGENT_*` name. The per-use server settings fill `MODEL_OVERRIDES`; an empty one uses the global value. |
| `STORAGE_PREFIX`                                                                                                                                                                                                                               | Prefix for table, container and queue names (tests use it).                                                                                                                                                                                   |
| `STORE_BACKEND`                                                                                                                                                                                                                                | The table store: `postgres` (default) or a dotted class path.                                                                                                                                                                                 |
| `BLOB_BACKEND`                                                                                                                                                                                                                                 | The blob store: `filesystem` (default; folder `BLOB_ROOT`, default `/blobs`) or a dotted class path.                                                                                                                                          |
| `QUEUE_BACKEND`                                                                                                                                                                                                                                | The queues: `postgres` (default) or a dotted class path.                                                                                                                                                                                      |
| `POSTGRES_DSN`                                                                                                                                                                                                                                 | Connection string of the PostgreSQL backends, required when one is chosen (`postgresql://user:password@host:5432/database`).                                                                                                                  |
| `BACKUP_SCHEDULE_TEXT`                                                                                                                                                                                                                         | Schedule text shown in the admin page; default "Saturdays at 03:00 UTC".                                                                                                                                                                      |
| `AUTH_PROVIDER`                                                                                                                                                                                                                                | `local` (default) or the dotted path of an identity provider class; see the [`accounts` README](../exams/accounts/README.md).                                                                                                                 |
| `PUBLIC_URL`                                                                                                                                                                                                                                   | Public address of the site (default `http://localhost:5173`); also the trusted CSRF origin.                                                                                                                                                   |
| `EXPORT_SERVICE_TOKEN`                                                                                                                                                                                                                         | Bearer token of the PDF workers.                                                                                                                                                                                                              |
| `MCP_PUBLIC_URL`                                                                                                                                                                                                                               | Public address of the MCP server.                                                                                                                                                                                                             |
| `FOUNDRY_AUTH`, `MODEL_TOKEN_PROVIDER`                                                                                                                                                                                                         | `key` (default) or `token`; with `token`, the function at the dotted path `MODEL_TOKEN_PROVIDER` returns the bearer token.                                                                                                                    |
| `FOUNDRY_ENDPOINT`, `FOUNDRY_API_KEY`, `FOUNDRY_EMBEDDINGS_DEPLOYMENT`, `FOUNDRY_PDF_DEPLOYMENT` (default `pdf`), `FOUNDRY_ASSISTANT_DEPLOYMENT` (default `assistant`), `FOUNDRY_CHAT_TOKENS_PER_MINUTE`                                       | The hosted models; see the [`ai` README](../exams/ai/README.md).                                                                                                                                                                              |
| `SIMILARITY_THRESHOLD`, `SIMILARITY_STRONG`                                                                                                                                                                                                    | Duplicate thresholds.                                                                                                                                                                                                                         |
| `CERTPREPPER_<SECTION>_<KEY>`                                                                                                                                                                                                                  | Any key of `system.toml`.                                                                                                                                                                                                                     |

Other fixed settings: `MEDIA_URL=/api/media/`, `UPLOAD_URL=/api/uploads/`.

## Tests

`../exams/tests/tooling/test_system_config.py` checks that every key in `system.toml` is read somewhere and every key the code reads exists, that overrides are typed, and that the prompt files are used.

```bash
docker compose run --rm --no-deps backend python manage.py test exams.tests.tooling
```
