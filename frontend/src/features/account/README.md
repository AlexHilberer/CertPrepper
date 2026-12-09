# Account feature

Signing in and the person's own settings: the sign-in screen for each authentication mode and the Settings page.

## Purpose

The sign-in screen, and the Settings page with the colour theme, the practice defaults, what each study mode remembers, the assistants connected over MCP and an account summary.

## Where it fits

A feature folder of the frontend. It imports only `shared/` (the `auth` session, `useAction`, `useTheme`, `Segmented`, `Switch`, `PageTitle`, `ConfirmDialog`, `Status`, `useFetch`, `api`, `analytics`, `format`, `pagination`) and no other feature.

- `Settings` is routed at `/settings` (`app/App.jsx`).
- `Login` has no route: `App` shows it instead of every route while the session says nobody is signed in (`user === null`).
- The signed-in user, `auth_mode`, preferences and badge counts are held by `shared/session/auth.jsx`, not by this feature.
- The app bar's user menu (`app/UserMenu.jsx`) links to Settings, My flags, Exam maintenance, Import and, for admins, Admin and Voice practice.

## Files

| File                      | What it does                                                                                                                                                                                                                                                                                                                              |
| ------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Login.jsx`               | The sign-in screen for the server's `auth_mode`: username and password form (`local`) or the edition's own sign-in view (`external.LoginView`); a "Can't reach the server" state with retry.                                                                                                                                              |
| `Settings.jsx`            | Settings page: the Study modes card (`StudySettings`), colour theme (Auto, Dark, Light), assistants, account text.                                                                                                                                                                                                                        |
| `StudySettings.jsx`       | The Study modes card: one tab per mode (practice, exam, index cards) with remember my results and that mode's options (practice: page size, verified only, own unverified, solutions at once, random order, mix, question number; exam: own unverified, mix, question number; cards: own unverified, random order, mix, question number). |
| `settingsHelp.js`         | The texts behind the "?" next to the three "Remember my results" switches.                                                                                                                                                                                                                                                                |
| `ConnectedAssistants.jsx` | The Assistants card: the connector address of the MCP server to copy, the list of connected assistants and a confirmed Disconnect. Hidden when the API reports no connector address.                                                                                                                                                      |

## How it works

- Auth modes: `shared/session/auth.jsx` reads `auth_mode` from `GET /api/auth/config/`.
  - `local`: the form posts to `/api/auth/login/`.
  - The edition's external mode (`shared/edition`): the sign-in happens outside the app and the Login screen shows `external.LoginView`. Settings appends `external.accountNote` to the account card. The self-hosted edition has none.
- Preferences are saved on every change with `PATCH /api/auth/preferences/` (`page_size`, `verified_only`, `reveal_solutions`, `own_unverified_practice`, `own_unverified_exam`, `own_unverified_cards`, `track_practice`, `track_exam`, `track_cards`, `show_number_practice`, `show_number_exam`, `show_number_cards`) and updated in the session; practice and exam mode read them. Turning off remembered progress stops answers and exam attempts from being stored.
- The theme is handled by `shared/hooks/useTheme.js`: Auto follows the system setting; Auto, Dark and Light are remembered in the browser only.
- Assistants: `GET /api/auth/assistants/` returns the connector URL and the connections; `DELETE /api/auth/assistants/<id>/` disconnects one.

## Interfaces

Calls `GET /api/auth/config/`, `POST /api/auth/login/`, `PATCH /api/auth/preferences/`, `GET /api/auth/assistants/` and `DELETE /api/auth/assistants/<id>/`. Analytics event `assistant_disconnected`.

## Tests

The feature has no Vitest files of its own; the theme and sign-in helpers are tested in `frontend/src/shared/lib` (`theme.test.js`, `authStart.test.js`). Run `docker compose exec frontend npm test`. UI check: `frontend/uicheck/run.sh mobile` covers Settings at phone width and signs in through local mode.
