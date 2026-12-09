# accounts

Who the caller is and what they may do: users, sign-in providers, roles, preferences and the permission rules every other area asks.

## Purpose

The area stores users in the `users` table, supports a local password sign-in, a sign-in through an OpenID Connect provider such as Authentik, a hook for another identity provider and a service token for the PDF workers, keeps per-user preferences, provides the user administration endpoints and defines the permission helpers used by the views of all areas above it.

## Where it fits

It is on the third level of [`exams/`](../README.md), beside `ai`. It may import `core` and `store` only (`permissions.py` uses `store.catalog` to list the exams a maintainer looks after). Everything above imports it, mainly `permissions.Permissions`, `IsAppAdmin` and `require_maintainer` in the views of `catalog`, `questions`, `practice`, `imports`, `exports`, `admin_api` and `media`. `config/settings.py` loads `identity.UserMiddleware`, `identity.UserAuthentication` and `identity.Anonymous`. The separate [`mcp_server/`](../../mcp_server/README.md) package reuses the sign-in helpers. Its routes are in `urls.py`, included by `exams/urls.py`.

## Files

| File              | What it does                                                                                                                                            |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `activity.py`     | `mark_seen` and `record_activity`: write `last_seen_at` at most every 15 minutes, touching only that field.                                             |
| `auth_views.py`   | Endpoints for config, CSRF cookie, login, logout, the current session (`/me`), display name and preferences.                                            |
| `identity.py`     | `UserMiddleware` (sets `request.user`), the service token user, `UserAuthentication` (CSRF or guard header), `Anonymous`, `login_required`.             |
| `local_auth.py`   | Password sign-in: create a local user, check a password, log in and out of the signed-cookie session.                                                   |
| `providers.py`    | `provider()`: `LocalProvider`, `OidcProvider`, or the class a dotted `AUTH_PROVIDER` names for another provider.                                        |
| `oidc.py`         | `AUTH_MODE=authentik`: the login redirect (state, PKCE), the callback at `/oidc/callback/`, discovery and the user registered from the userinfo answer. |
| `permissions.py`  | `Permissions` (the rules, including `require_any_maintained`), `require_maintainer`, `require_admin`, `IsAppAdmin`, `AdminOnlyForWrites`.               |
| `preferences.py`  | The allowed preferences and their defaults, and validation of changes.                                                                                  |
| `urls.py`         | The routes of this area (`auth/...` and `users/...`).                                                                                                   |
| `user_admin.py`   | Admin endpoints to list users, change a role or maintained exams, and delete a user (`load_user` gives the user or a 404).                              |
| `user_cleanup.py` | What deleting a user removes, and when it is refused.                                                                                                   |

## How it works

```mermaid
flowchart TB
    Request --> Token{"service token matches?"}
    Token -->|"yes, GET/HEAD or exports refresh"| Service["ServiceUser (admin), no CSRF"]
    Token -->|no| Mode{"AUTH_PROVIDER"}
    Mode -->|"dotted path"| Header["provider.load_user(request)"]
    Mode -->|local| Cookie["signed-cookie session user_id"]
    Header --> Found{"user found?"}
    Cookie --> Found
    Found -->|yes| User["request.user"]
    Found -->|no| Anon["Anonymous, refused by IsAuthenticated"]
```

- **Request flow.** `UserMiddleware` first checks the service token (`Authorization: Bearer <EXPORT_SERVICE_TOKEN>`, compared in constant time). A matching token gives the `ServiceUser` (role admin), but only for GET and HEAD, for `POST /api/admin/exports/refresh/` and for the exporter's `/api/export-service/` endpoints; it also skips CSRF. Otherwise `request.user` is a lazy `load_user`: `provider().load_user(request)` (for `local` the user whose id is in the signed-cookie session). Nobody found gives `Anonymous`. DRF's default permission is `IsAuthenticated`, so the whole API needs a login; only `/api/auth/config/`, `/api/auth/csrf/`, `/api/auth/login/`, and the health check are open.
- **Auth providers** (`AUTH_PROVIDER`, default `local`): a provider has `name`, `password_login`, `load_user(request)` and `enforce_csrf(request)`; `GET auth/config/` returns `{"auth_mode": name}`. `AUTH_PROVIDER` may also be the dotted path of such a class, so another edition can put its own identity in front of the site.
  - `local`: username and password; the users come from the environment (`ensure_users` creates or updates them at every start with `local_auth.create_local_user`). Sessions are signed cookies; `CsrfView` sets the CSRF cookie and the login view is CSRF protected.
  - `authentik` (`AUTH_MODE=authentik`, while `AUTH_PROVIDER` is `local`): sign-in through an OpenID Connect provider with the authorization code flow and PKCE. `GET /api/auth/oidc/login/` sends the person to the provider; the provider returns to `/oidc/callback/` (the one route outside `/api`, the address registered with the provider), which checks the state, exchanges the code, reads the userinfo and signs the person in with the same signed-cookie session as `local`. The first sign-in creates the user `oidc-<sub>` as a plain user (username: email, else `preferred_username`, else the id); addresses in `OIDC_ADMIN_EMAILS` are promoted to admin at sign-in and never demoted; the display name is taken from the provider only while the person has none. A failed or repeated callback gives a 400 page and no session. `COOKIE_DOMAIN` shares the session and CSRF cookies between the app host and the API host.
  - A provider with `password_login = False` (such as `authentik`) makes the login endpoint answer 403.
- **Roles and rules** (`Permissions`, one object per user). Roles are `user`, `maintainer` and `admin`.
  - Admins maintain every exam; a maintainer maintains the slugs in `User.maintained_exams`; `can_maintain(exam)` is that test.
  - `can_edit_question`: a maintainer of the exam, or the creator (by username) while the question is Unverified.
  - `require_maintainer` raises 403; `IsAppAdmin` guards admin-only endpoints; `AdminOnlyForWrites` leaves list views open and makes POST admin-only.
  - The other rules (verify, delete, retire need a maintainer; delete exams and providers, restore, purge need an admin) are applied in the views with these helpers.
- **Preferences.** `page_size` (25, 1, 5, 10, 50), `verified_only` (practice: on shows only verified questions, off every question), `reveal_solutions`, `own_unverified_practice`, `own_unverified_exam` and `own_unverified_cards` (also use the unverified questions the person created in that mode, on by default; unverified questions of others are never used), `random_cards` (index cards: weak cards more often, or in question order), and the shuffle seeds `random_practice`, `mix_practice`, `mix_cards` and `mix_exam` (up to nine digits when the shuffle is on, so the same seed gives the same order again; empty when it is off; a person who never chose gets the shuffle on with a seed derived from their id, `default_seed`, so it is theirs and stable; saving an empty text switches it off for good), `show_number_practice`, `show_number_exam` and `show_number_cards` (show the question number on the card in that mode, off by default), `track_practice`, `track_exam` and `track_cards` (what each study mode remembers, on by default; an older single `track_progress` stays the answer for a mode until it is set) the slug list `pinned_exams` and the map `exam_weights` (exam slug to area id to weight, the area spread chosen in exam mode, at most 200 exams with 60 areas each, weights 0 to 1,000,000; exams without weights are dropped); the first value is the default and unknown keys or values give a 400. Saving `pinned_exams` drops slugs of unknown exams before the cap of 50 is checked.
- **Deleting a user.** `DELETE /api/users/<id>/` (admin) is refused for yourself and while the person has an import in progress. It removes the account first, then their progress, exam attempts and MCP tokens. Questions, flags, panels and finished imports stay. A provider that registers people on first sign-in registers them again as plain users on their next request.
- **Last seen.** Sign-in and requests set `last_seen_at`, throttled to 15 minutes. The write touches only that field, so a role change made meanwhile is kept.

## Interfaces

- Endpoints (under `/api/`): `GET auth/config/`, `GET auth/csrf/`, `POST auth/login/`, `POST auth/logout/`, `GET auth/me/`, `PATCH auth/profile/` (display name, 1 to 150 characters), `PATCH auth/preferences/`, `GET users/` and `PATCH` or `DELETE users/<id>/` (admin). `/me` returns `id, username, display_name, role, is_admin, maintained_exams, review_count, preferences`; the `id` keys the account counts and the saved exam sessions in the browser.
- Environment: `AUTH_PROVIDER`, `AUTH_MODE`, `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`, `OIDC_SCOPES`, `OIDC_ADMIN_EMAILS`, `COOKIE_DOMAIN`, `PUBLIC_URL`, `EXPORT_SERVICE_TOKEN`.
- Table `users` (partition `u`).

## Tests

`../tests/accounts/` covers auth, the local provider, permissions, preferences and `ensure_users`.

```bash
docker compose run --rm --no-deps backend python manage.py test --parallel 4 exams.tests.accounts
```
