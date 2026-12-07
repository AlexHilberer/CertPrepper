# app

The application shell: top bar, route table, user menu, notification banners, theme toggle and the loading screen.

## Purpose

`app/` wires the screens of `features/` together and owns no business logic.

## Where it fits

The top layer: it may import `shared/`, `domain/` and `features/`. Only `src/main.jsx` imports it (`App.jsx`). `styles/index.js` loads its stylesheets `styles/app/shell.css` and `styles/app/loader.css`.

## Files

| File               | What it does                                                                                                                                                                                                                                                        |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `App.jsx`          | The shell and the route table (listed in the [src README](../README.md)): app bar with brand and theme toggle, the loading screen, a spinner, the login page or the routes depending on the session, page-view tracking, error boundary reset on every path change. |
| `BrandLoader.jsx`  | The loading screen: overlay, progress bar and exit around the shared `BrandLogo`.                                                                                                                                                                                   |
| `GenericStage.jsx` | The loading screen's scene for the generic brand (the default): the mark with the block-letter CERTPREPPER word under it (the whole stage flies to the hero) and `GenericSync`, an rsync-style `syncing <file> [████░░] 43%` line that replaces the progress bar.   |
| `loaderReady.js`   | When the loading screen may go: the sign-in has settled and, on the start page, its data is in.                                                                                                                                                                     |
| `Banners.jsx`      | Renders the current banners stacked under the app bar; a failure is an `alert` (announced at once), the others are polite `status` messages, each with a close button.                                                                                              |
| `ThemeToggle.jsx`  | The Dark and Light pill buttons in the app bar; they show the theme that is applied now.                                                                                                                                                                            |
| `UserMenu.jsx`     | The user button at the bottom of the page and its menu. Arrow keys move between items; the menu closes on a route change.                                                                                                                                           |

## How it works

- Loading screen: `App` shows `BrandLoader` while `useAuth().showsLoader` is true, that is once per page load and only when the sign-in is not already known to be signed out (see [session](../shared/session/README.md)). It stays at least 2 s so the animation gets going, then until `ready` (`loaderReady`) is true. It scales with the viewport (`min(80vw, 480px, 80vh)`), shows "Waking up the server…" after 15 s, follows `data-theme` and is short and static with reduced motion. On the start page it does not fade: its logo flies (a FLIP transform from its own box to the hero's `[data-brand-target]`) into the spot beside the heading while the backdrop clears, and the hero's own logo takes over when the loader unmounts (`brand:arrived`; `brand:skipped` when there was no spot or motion is reduced).
- Access: Exam maintenance shows for admins and for people who maintain at least one exam (`user.maintained_exams`); Voice practice and Admin only for admins. The pages check as well, so typing the address does not bypass it.
- Menu: Settings, Voice practice and Admin (the last two for admins) and Log out. Import questions, Exam maintenance and My flags are buttons on the start page (`features/catalog/QuickActions.jsx`) with their badges from `shared/session/useBadges.js`.
- Banners: `useAction` (in `shared/hooks`) pushes messages into the provider of `shared/session/notify.jsx`; `Banners` only draws them. A success closes itself after six seconds, a failure stays until closed, a slow action shows a spinner.
- Theme: `ThemeToggle` calls `useTheme().select`, which saves the choice in `localStorage` and updates `data-theme` on `<html>`. Choosing Auto (follow the system) happens in Settings.

## Interfaces

- `App` reads `useAuth()` (`user`, `isSettled`, `showsLoader`) and `useStartDataReady` from `shared/session`.
- `BrandLoader` takes one prop, `ready`; it never ends on its own before the minimum duration has passed.
- `Banners` reads the banner list from `useNotify()` and calls its `dismiss`.

## Tests

`loaderReady.test.js` sits here. Run the suite with `docker compose exec frontend npm test`.
