# lib

Plain JavaScript modules without React: the API client and its helpers, the read cache, optimistic updates, banner and theme logic, Markdown and picture helpers, list and page maths, and the analytics wrapper.

## Purpose

Keeping logic here makes it testable without a DOM; hooks and components are thin wrappers around it.

## Where it fits

Part of `shared/`; it imports only other files of `shared/`. Hooks, components, domain code and features call into it. Every file has a Vitest test next to it.

## Files

| File                | What it does                                                                                                                                                                                                                                                                                                     |
| ------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `usageEvents.js`    | Privacy-friendly Application Insights wrapper: `trackPage`, `trackEvent`, `trackError` (see "Analytics" below).                                                                                                                                                                                                  |
| `api.js`            | The `api` object, one method per backend endpoint, built on one `request` function (see "How it works").                                                                                                                                                                                                         |
| `apiErrors.js`      | Reads error bodies: `fieldErrors` (DRF `{field: [message]}` to `{field: message}`), `isSessionExpired`, `readJson`, `failureOf` (an `Error` with `status` and `fields`).                                                                                                                                         |
| `authStart.js`      | `currentUserOrNull`: a 401 or 403 from `/api/auth/me/` means signed out, anything else is rethrown.                                                                                                                                                                                                              |
| `cropBox.js`        | Box maths for the picture cropper: clamp inside the image, drag a handle, build a box between two points, compare boxes.                                                                                                                                                                                         |
| `focusTrap.js`      | The focusable selector and the Tab wrap-around index used by `Dialog`.                                                                                                                                                                                                                                           |
| `format.js`         | Number, date, date-time and short-day formatting in one locale (`en-GB`; an unparsable date gives an empty string), `percentOf` (rounded share) and `pluralize(count, noun, verbs?, plural?)`.                                                                                                                   |
| `listOps.js`        | Immutable list helpers (`insertAt` for text, `replaceAt`, `removeAt`, `move`, `toggleItem`, `shiftAnswer`, `nextId`, `removePlaceholder`).                                                                                                                                                                       |
| `markdownFormat.js` | `applyFormat(text, start, end, kind)`: wraps or prefixes a selection for bold, italic, underline, strike, code, heading, bullet, numbered and link.                                                                                                                                                              |
| `markdownImages.js` | Finds the app's own pictures in Markdown, replaces a link, and splits a text into text and image segments and back.                                                                                                                                                                                              |
| `notifications.js`  | Banner logic: tones, lifetime (success 6 s), failure and slow wording, `showBanner` and `dismissBanner`.                                                                                                                                                                                                         |
| `optimistic.js`     | `optimistically({ apply, revert, save })` and set helpers `withId` and `withoutId`.                                                                                                                                                                                                                              |
| `pagination.js`     | Page size constants, `pageCountOf`, page number list with gaps, parsing of `page` and `size` from the URL, `clampPage`.                                                                                                                                                                                          |
| `polling.js`        | `pollUntil` (ask until an answer, a timeout or cancellation), `pause` and the wake-up timings.                                                                                                                                                                                                                   |
| `query.js`          | `queryString(params)` (`?a=1&a=2`; arrays repeat the key; '', null, undefined and false are skipped) and `paramValues`.                                                                                                                                                                                          |
| `storage.js`        | `safeStorage(storage, onError)`: `get`, `set` and `remove` that never throw.                                                                                                                                                                                                                                     |
| `examCodes.js`      | Remembers the code (AI-500) of every exam the app has loaded, so the breadcrumbs never show the slug while an exam loads. |
| `requestCache.js`   | The five-minute read cache and the rules of what is cached and what clears it.                                                                                                                                                                                                                                   |
| `search.js`         | Accent- and punctuation-insensitive search; `searchExams` puts exams whose code starts with the query first.                                                                                                                                                                                                     |
| `selection.js`      | Logic of `SearchSelect`: `filterOptions`, `groupOptions`, `isChecked`, `toggleValue` ("empty means all" or none), `selectAll`, `canSelectAll`, `summarize`, `moveActive` (the row to highlight after an arrow, Home or End key).                                                                                 |
| `swaAuth.js`        | Static Web Apps sign-in and sign-out URLs (`loginUrlBack(path)` signs in and returns to a page; `mayRelogin` allows that once per two minutes), the person's name from `/.auth/me`, and `readEdgeSignIn` (who the platform says is signed in, answered without waking the API; unknown outside Static Web Apps). |
| `tabKeys.js`        | Which tab an arrow, Home or End key moves to.                                                                                                                                                                                                                                                                    |
| `textPreview.js`    | A short plain-text preview of a Markdown stem (pictures become a marker, `[image]` by default; `stripHtml` drops tags instead of Markdown marks).                                                                                                                                                                |
| `clampShift.js`     | How far to shift a popover sideways to stay inside the screen, and whether it should open above its button instead of running off the bottom (used by `HelpTip`).                                                                                                                                                |
| `theme.js`          | Theme choices (`auto`, `dark`, `light`), resolving auto from the system, reading and writing the saved choice.                                                                                                                                                                                                   |

## How it works

### API client (`api.js`, `apiErrors.js`)

`verifiedOnly` of the exam, progress, overview and question calls is `false` (every question), `true` (verified ones) or `'own'` (verified ones plus the unverified ones the person created).

```mermaid
flowchart TD
  R["api.method()"] --> Q{"cacheable GET?"}
  Q -- "no" --> S["send: fetch with headers"]
  Q -- "yes" --> H{"in the cache?"}
  H -- "yes" --> Z["copy of the cached answer"]
  H -- "no" --> I{"same read in flight?"}
  I -- "yes" --> J["share that request"]
  I -- "no" --> S
  S --> W{"write that can change reads?"}
  W -- "yes" --> X["clear the cache"]
  S --> K["answer: cache.set with its generation"]
  S --> E{"401 or sign-in 403?"}
  E -- "yes" --> V["window event auth:expired"]
```

- Every call goes through `request(path, { method, body, headers })`. Unsafe methods send `X-CSRFToken` (from the cookie) and `X-Requested-With: CertPrepper`, which the backend requires behind the Static Web App. Bodies are JSON, `FormData` (uploads) or a raw `Blob` (import pieces).
- Question writes pass the version the page showed as `If-Match`, so the server answers 409 when someone else saved first.
- Errors become `Error` objects with `status` and `fields`. A 401, or a 403 whose text says nobody is signed in or the CSRF check failed, dispatches the `auth:expired` window event (not for `/api/auth/` paths); the session provider then shows the login page. Other 403s are ordinary errors. A network failure says the server could not be reached.

### Read cache (`requestCache.js`)

- GET answers for providers, exam lists, exam details and question pages are kept in memory for 5 minutes (copies in and out). The same cacheable read asked while it is still on its way shares one request, and every caller gets its own copy.
- Any write clears the cache, except harmless ones (auth reads, progress, attempts, exam start, exports, checks, similar-question search, flags, import start, bulk and items, flag seen, users). Your own edits show at once; other people's changes after at most 5 minutes.
- A read that began before a clear is not stored (generation counter). Review, admin, progress and auth reads are never cached.
- `api.forgetReads()` clears the cache by hand; a finished question check calls it, since the verifier may have changed questions.
- A new backend URL that should be cached, or that must not clear the cache, needs a line in `requestCache.js` (`CACHEABLE`, `HARMLESS_WRITES`).

### Bundled reads (`api.examOverview`)

- `api.examOverview(slug, { parts, size, verifiedOnly, examVerifiedOnly })` (`parts` defaults to all four) asks `GET exams/<slug>/overview/` once and hands its four parts (exam, progress, study, attempts) to the single reads that follow (`api.exam`, `progress`, `study`, `attempts`) of the same paths, so a page that already uses those hooks needs one round trip. The call must come before the reads (an effect placed first). A part is taken once, is dropped 30 seconds after it arrived and by any write, and a failed bundle makes the single reads go to the server as usual (`createPrimed` in `requestCache.js`).

### Optimistic updates (`optimistic.js`)

`optimistically` runs `apply` (show the result now), then `save`; if saving throws it runs `revert` and rethrows. The import review, Exam maintenance, flag answers, the question card delete and the practice runner use it.

### Banners (`notifications.js`)

Pure rules for the messages that `hooks/useAction.js` pushes into `session/notify.jsx`: tones `success`, `error`, `slow`, `info`; a success disappears after 6 seconds, the others stay until closed; a slow notice appears after 4 seconds by default.

### Theme (`theme.js`)

The choice is stored in `localStorage['theme']` as `dark` or `light`; Auto removes the key and follows `prefers-color-scheme`. `index.html` applies it before the first paint; `hooks/useTheme.js` keeps it live.

### Analytics (`usageEvents.js`)

Reports to Application Insights (workspace-based, so the data is also in Log Analytics). Without `VITE_APPINSIGHTS_CONNECTION_STRING` (a string containing `InstrumentationKey=`) nothing is loaded or sent and every call resolves to nothing. `deployment/azure/deploy.sh frontend` builds the connection string from the Terraform output `appinsights_connection_string` into the bundle.

Privacy: no cookies (`disableCookiesUsage`), no browser storage (`isStorageUseDisabled`), no user or session ids (`anonymize` removes the `ai.user.*` and `ai.session.id` tags), and only the path is reported (no query string or fragment). `safeProperties` keeps only finite numbers and strings up to 40 characters without runs of whitespace, so no text a person typed is sent; booleans are dropped, so a count or a short word is sent instead. Properties arrive in `customDimensions` as text (use `toint(...)` in queries). The workspace is capped at 0.1 GB per day in the Terraform monitoring settings.

| Application Insights table                  | What is reported                                                                                                                                                                                                                                     | Source                                             |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------- |
| `pageViews`                                 | Path of every screen, for example `/microsoft/az-104/questions`                                                                                                                                                                                      | `trackPage` on every route change in `app/App.jsx` |
| `exceptions`                                | React render errors, `source` = `react`                                                                                                                                                                                                              | `shared/ui/ErrorBoundary.jsx` via `trackError`     |
| `customEvents`                              | `exam_started`, `random_practice_started`, `mixed_practice_started`, `import_started`, `import_uploaded`, `import_committed`, `assistant_disconnected`, `helper_turn`, `question_submitted`, `question_edited`, `question_flagged`, `progress_reset` | `trackEvent` in the features                       |
| `requests`, `traces`, `exceptions` (server) | The API's own telemetry                                                                                                                                                                                                                              | Functions host, not this code                      |

Events are added with `analytics.trackEvent('name', { count: 3 })`: names in `snake_case`, never text a person typed.

```kusto
// Most visited screens, last 7 days
pageViews
| where timestamp > ago(7d)
| summarize views = count() by name
| top 20 by views desc

// Imports from start to commit, with the number of questions added
customEvents
| where name in ("import_started", "import_committed")
| extend added = toint(customDimensions.accepted)
| summarize started = countif(name == "import_started"), committed = countif(name == "import_committed"), questions_accepted = sum(added)

// Front-end errors
exceptions
| where timestamp > ago(7d) and tostring(customDimensions.source) == "react"
| summarize errors = count() by type, outerMessage
| top 20 by errors desc
```

## Tests

Run `docker compose exec frontend npm test`. `usageEvents.test.js` uses a fake SDK and checks that nothing is sent without a connection string and that identifiers and long or non-primitive properties are removed.
