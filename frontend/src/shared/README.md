# shared

Code with no knowledge of exams or questions that every other layer can use: generic UI components, plain logic helpers, React hooks and the session providers.

## Purpose

`shared/` is the bottom layer. It supplies the building blocks (API client, banners, dialogs, data-loading hooks, sign-in state) so that features do not reimplement them.

## Where it fits

It imports nothing outside `shared/` (checked by `src/architecture.test.js`). `domain/`, `features/` and `app/` use it, and `main.jsx` mounts its two providers.

| Folder                        | Contents                                                                                                       |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------- |
| [ui/](ui/README.md)           | Generic components: dialogs, tabs, switches, the Markdown field with picture crop, form pieces, help tips.     |
| [lib/](lib/README.md)         | Pure logic and the API client; includes the analytics entry point.                                             |
| [hooks/](hooks/README.md)     | `useFetch`, `useAction`, `usePopover`, `useTheme` and other hooks.                                             |
| [edition/](edition/README.md) | The build-time edition: sign-in and analytics that differ between deployments.                                 |
| [session/](session/README.md) | `AuthProvider` and `NotifyProvider`, which hold the signed-in user and the banners, and the start-up sequence. |

## How it works

- `lib/` holds logic as plain functions so it can be tested without React; hooks and components in `hooks/` and `ui/` are thin wrappers around it.
- Requests go through one client (`lib/api.js`), which adds the headers the backend requires, caches a few reads for five minutes and signals an expired session.
- Results of user actions are reported through banners (`hooks/useAction.js` and `session/notify.jsx`).
- Where `shared/` needs something from the page (the user, the banners), it reads a context provider mounted in `main.jsx`. Outside a provider, `useNotify` does nothing, which keeps component tests simple.

## Interfaces

- Imports go one way: `ui/` and `hooks/` may use `lib/` and `session/`; `lib/` uses only other `lib/` files.
- Context: `useAuth()` for the user, badges and sign-in actions; `useNotify()` for banners.
- Network: all backend calls go through `api` in `lib/api.js`; no other file calls `fetch` for the API.

## Adding code

- Logic without React goes in `lib/` with a test next to it.
- A component that knows about exams or questions belongs in `domain/` or a feature, not here.
- A new file is added to the Files table of its folder's README; `python3 docs/check_readmes.py` checks that.

## Tests

Tests sit next to the files in each subfolder: `docker compose exec frontend npm test`.
