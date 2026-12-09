# session

The two React context providers of the app, who is signed in (`AuthProvider`) and which banners are showing (`NotifyProvider`), and the start-up sequence behind the first.

## Purpose

`session/` decides what the first screen is: the external sign-in (if the edition has one), the login page, the loading screen or the app. It makes the first calls of a visit in parallel so a sleeping server is asked as early as possible.

## Where it fits

Part of `shared/`, so it imports only `shared/` (`lib/` and itself). `main.jsx` mounts both providers; everything below reads them with `useAuth()` and `useNotify()`. `app/App.jsx` shows the loading screen and `app/Banners.jsx` draws what `NotifyProvider` holds.

## Files

| File                | What it does                                                                                                                              |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `auth.jsx`          | `AuthProvider` and `useAuth`: the signed-in user, badge counts, sign-in method and the actions around them.                               |
| `sessionStart.js`   | `startSession`: the first calls of a visit, all at once (method, person, counts, CSRF), with the wake-up retries; tested with a fake API. |
| `rememberedMode.js` | The sign-in method this browser saw last (`local` or the edition's external mode), in `localStorage` (a deploy constant, not secret).     |
| `bootData.js`       | `prefetchStartData` and `useStartDataReady`: the providers and exams of the start page, asked once while the person is being signed in.   |
| `badges.js`         | `readBadges`: the review and unseen-flag counts, taken from the badges answer, else from the user object.                                 |
| `useBadges.js`      | Hook that reads those counts from the session through `readBadges`; used by the user menu and the start page.                             |
| `notify.jsx`        | `NotifyProvider` and `useNotify`: the list of banners with `show`, `dismiss` and `newId`.                                                 |

## How it works

```mermaid
flowchart TD
  A["AuthProvider starts"] --> B["external.readSignIn() (editions with an external sign-in)"]
  B -- "signed out" --> L["Login page: external sign-in at once, no loader, no API call"]
  B -- "signed in, or unknown (no external sign-in)" --> S["showsLoader = true: loading screen"]
  S --> P["startSession: calls in parallel"]
  P --> C["/api/auth/config/ (skipped when the mode is remembered)"]
  P --> M["/api/auth/me/ (retried up to 60 s)"]
  P --> G["/api/auth/badges/"]
  C --> F["CSRF cookie unless isExternal(mode)"]
  S --> D["prefetchStartData: providers and exams"]
  M --> U["user known: isSettled"]
  D --> U
  U --> R["loading screen ends, app or Login shows"]
```

`AuthProvider` first calls `edition.external.readSignIn()` when the edition has an external sign-in (see `shared/edition`; it is answered by the platform without waking the API). If nobody is signed in, the person gets that sign-in straight away. Otherwise (signed in, unknown, or the self-hosted edition, which has none) `showsLoader` becomes true and `sessionStart.js` makes these calls at once:

1. `/api/auth/config/`, skipped when this browser remembers the sign-in method in `localStorage` key `certprepper-auth-mode` (`rememberedMode.js`); a different confirmed method replaces the remembered one.
2. `/api/auth/me/`. Only a 401 or 403 means nobody is signed in (`lib/authStart.js`); any other failure is asked again every 3 seconds for up to 60 seconds, so a Function that is waking up is waited for instead of guessed at.
3. `/api/auth/badges/`.
4. The CSRF cookie, unless `isExternal(mode)` (passed to `startSession`) says the sign-in is external.
5. With an external sign-in, the name it reports is saved with `PATCH /api/auth/profile/` when it differs.

`bootData.js` starts the start page's own reads (providers, exams) at the same moment (`useStartDataReady`), so `App` keeps the loading screen until the start page can be shown complete.

`user` is `undefined` while loading, `null` when signed out and an object when signed in. The context value also exposes `isSettled` (the user is known), `showsLoader` (the loading screen may show), `badges` (loaded with the user), `authMode`, `retry`, `login`, `logout` (with an external sign-in it navigates to `external.logoutUrl`), `savePreferences` and `refreshUser` (reloads the user and the badges). The `auth:expired` window event fired by `lib/api.js` signs the person out locally, which shows the login page; with an external sign-in it first goes through `external.loginUrlBack(path)` and returns to the same page (at most once, as `external.mayRelogin` decides, so a failing sign-in cannot loop). The same happens when the tab becomes visible and `readSignIn()` says nobody is signed in. A retry after a failed start shows the spinner, not the loading screen again.

`NotifyProvider` keeps banners in a reducer (`lib/notifications.js`). `showBanner` replaces a banner with the same id in place, so a "taking longer" notice turns into the result. A success banner removes itself after six seconds; the other tones stay until dismissed. `show` returns the banner id. `useNotify` falls back to a no-op object outside the provider.

## Tests

`badges.test.js`, `bootData.test.js`, `rememberedMode.test.js` and `sessionStart.test.js` sit here; banner and sign-in rules are tested in `lib/` (`notifications.test.js`, `authStart.test.js`). Run `docker compose exec frontend npm test`.
