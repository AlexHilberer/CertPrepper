# MCP server

## Purpose

A server for the Model Context Protocol that lets an AI assistant (a chat app) practise certification questions with a person: list exams, show where they stand, read one question at a time, check the answer and save the progress as that person. It is a separate web application from the Django API, with its own OAuth 2.1 authorisation server so that an assistant can be connected by the person without sharing a password.

## Where it fits

A separate top-level package next to `config` and `exams`; it is not part of the layered `exams` app. It may use `core`, `store`, `ai`, `accounts`, `catalog`, `questions`, `practice` and `assistants`; in practice it uses `exams.assistants.mcp_data.service` for all practice logic, `exams.store.mcp_vault` and `users` for storage, and `exams.accounts.local_auth` for the password sign-in. It needs the `mcp` and `uvicorn` packages (`backend/requirements-mcp.txt`), which the dev image installs. Nothing imports it.

## Files

| File          | What it does                                                                                                                                                                     |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `app.py`      | `build_app`: the MCP server with its OAuth settings, tools, sign-in routes and DNS-rebinding protection, as one ASGI app (streamable HTTP at `/mcp`, stateless, JSON responses). |
| `asgi.py`     | The uvicorn entry point: sets up Django, then `application = build_app()`.                                                                                                       |
| `provider.py` | The OAuth authorisation server: dynamic client registration, authorisation codes, access and refresh tokens, revocation.                                                         |
| `login.py`    | The routes of the sign-in flow: `/oauth/login`, `/oauth/login/local`, `/oauth/callback`, `/oauth/consent`, and `/health`.                                                        |
| `pages.py`    | The small HTML pages a person sees: the password form, the consent page, and refusals.                                                                                           |
| `tools.py`    | The five tools an assistant gets, each acting as the signed-in person.                                                                                                           |

`instructions.md` (not a source file, so not in the table) is runtime content, not documentation: the system instructions sent to every connected assistant, which describe how to run a practice session. Edit it to change the assistant's behaviour.

## How it works

```mermaid
sequenceDiagram
    participant A as Assistant
    participant S as MCP server
    participant P as Person in browser
    participant E as Password form or external identity
    A->>S: register (dynamic client registration)
    A->>S: authorize with PKCE and resource
    S->>P: redirect to sign-in
    P->>E: sign in
    E->>S: callback
    S->>P: consent page
    P->>S: Allow
    S->>A: redirect with one-time code
    A->>S: exchange code for tokens
    A->>S: tool call with bearer token
```

**Connecting an assistant.** The app registers itself (RFC 7591 dynamic registration; redirect addresses must be https or on `localhost`, `127.0.0.1` or `[::1]`; at most `max_clients` = 500). It sends the person to `/authorize` with PKCE and a `resource` that must be this server's `/mcp` URL; the only scope is `practice`. `provider.authorize` stores a pending state and sends the person to `/oauth/login`. There they sign in with a local password (`MCP_IDENTITY=local`, the default) or, when `MCP_IDENTITY` names an external identity class, through that provider's redirect flow with callback `<mcp url>/oauth/callback`. Nobody is created here: the person must already have signed in to the web app once. A consent page then names the app, where it will be sent back to, and what it may do (list exams, show questions, check answers, save progress) and needs an explicit Allow. The consent form is tied to the browser by a hashed nonce in a `SameSite=Strict` cookie, and each state is single use.

**Tokens.** After consent the server issues a one-time authorisation code (valid `code_seconds` = 300) and exchanges it for an access token (`access_token_seconds` = 3600) and a refresh token (`refresh_token_days` = 30). Refreshing consumes the old refresh token and cannot widen the scope. Revoking one token removes the person's whole connection with that app. A registered app that never gets tokens is forgotten after `unused_client_seconds` (7 days); one that did stays as long as its refresh tokens can live. Tokens are validated against the resource, so a token for another server is useless here.

**Storage.** Tables `mcpclients` (registered apps), `mcpstates` (pending sign-ins and consents), `mcpcodes` and `mcptokens`, all partition `p`, accessed through `exams/store/mcp_vault.py`. Codes and tokens are stored as SHA-256 digests, so a leaked table gives nobody access, and every record has an expiry that is checked on read. The tables are not backed up. Client secrets are stored in plain text on purpose: the SDK compares the stored secret with the one sent to `/token` (already in constant time), so a hash would break token exchange. The consent page shows the redirect host prominently.

**Tools** (`tools.py`): `list_exams(query)`, `get_exam(exam)`, `next_question(exam, areas, focus)`, `repeat_question(question_token)` and `check_answer(question_token, answer)`. Each call looks up the person from the access token (a deleted person gets a "connect again" error) and runs the service call in a thread pool. Questions come without answers or explanations; up to `max_pictures` (4) pictures under `max_picture_kb` (1,536) are sent as images, others are only mentioned. The instructions require one question per `next_question` call.

**Running.** Compose service `mcp` on port 8001 (`uvicorn mcp_server.asgi:application`, `MCP_IDENTITY=local`). Another edition can run the same application behind its own ingress with its own `MCP_PUBLIC_URL` and `MCP_IDENTITY`.

## Interfaces

- MCP endpoint `POST <MCP_PUBLIC_URL>/mcp` (bearer token); OAuth metadata and `/authorize`, `/token`, `/register`, `/revoke` come from the MCP SDK; the custom routes are in `login.py`.
- Environment: `MCP_PUBLIC_URL` (required), `MCP_IDENTITY` (`local`, the default, or the dotted path of an external identity class with `begin(public_url) -> (redirect_url, flow)` and `finish(flow, query) -> email`, which raises `login.SignInRefused` to refuse), `MCP_ALLOWED_ORIGINS` (comma list), plus the storage settings.
- Settings `[assistant]` in `backend/config/system.toml`.
- A person lists and disconnects their assistants in the web app (Settings, Assistants): see [../exams/assistants/mcp_data/README.md](../exams/assistants/mcp_data/README.md).

## Tests

`backend/exams/tests/assistants/test_mcp_server.py` (needs the `mcp` package and the postgres service). Run `docker compose run --rm --no-deps backend python manage.py test exams.tests.assistants --parallel 4` from `deployment/local`.
