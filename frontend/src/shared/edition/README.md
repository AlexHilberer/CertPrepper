# edition

The build-time edition: the parts of the app that differ between deployments, namely an external sign-in and analytics.

## Purpose

The self-hosted app signs in with a password and sends no analytics. Another edition can plug in its own sign-in and analytics without changes elsewhere in the app.

## Where it fits

Part of `shared/`. `session/auth.jsx`, `session/rememberedMode.js`, `lib/usageEvents.js`, `features/account` (Login, Settings) read `edition`.

## Files

| File       | What it does                                                                                                                      |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `index.js` | Exports `edition`: the module of this folder named by build-time `VITE_EDITION` (default `local`), found with `import.meta.glob`. |
| `local.js` | The self-hosted edition: `{ name: 'local', external: null, analytics }` with no-op `trackPage`, `trackError`, `trackEvent`.       |

## How it works

An edition is a module in this folder whose default export has `name`, `analytics` (`trackPage`, `trackError`, `trackEvent`) and `external`, which is `null` or a sign-in the platform handles outside the app:

`{ mode, LoginView, readSignIn(), mayRelogin(storage), loginUrlBack(path), logoutUrl, accountNote }`

- `mode`: the `auth_mode` the backend reports for it.
- `LoginView`: component shown on the login page.
- `readSignIn()`: resolves `{ state: 'signed-in' | 'signed-out' | 'unknown', name? }` without calling the API.
- `mayRelogin(storage)` and `loginUrlBack(path)`: whether to sign in again after an expired session, and the URL that does so and returns to `path`.
- `logoutUrl`: where logout navigates. `accountNote`: text added to the Settings account card.

An unknown `VITE_EDITION` fails at start with an error naming it.
