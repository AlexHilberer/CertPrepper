# src

All source code of the React app, split into layers so that dependencies point one way and a screen can change without touching unrelated ones.

## Purpose

`main.jsx` is the entry point. Code lives in four layers (`app`, `features`, `domain`, `shared`); `styles/` and `assets/` hold no logic.

## Where it fits

Vite builds it from `../index.html`, which loads `main.jsx`. All imports are relative (no alias). `architecture.test.js` enforces this import rule:

```mermaid
flowchart TD
  main["main.jsx"] --> app
  app["app/ (shell, routes, menu)"] --> features
  features["features/&lt;name&gt;/ (one per area)"] --> domain
  features --> shared
  domain["domain/ (question and exam building blocks)"] --> shared
  shared["shared/ (ui, lib, hooks, session)"]
  features -. "editor and imports only" .-> qf["features/question-form"]
```

- `shared/` imports nothing outside itself.
- `domain/` may import `shared/` and itself.
- `features/<name>/` may import `shared/`, `domain/` and its own files. No feature imports another feature, except that `editor` and `imports` may import `features/question-form`.
- `app/` and `main.jsx` may import everything; only `main.jsx` imports `app/`.
- Every source file lives in one of the four layers; only `main.jsx` and `architecture.test.js` sit at the top.

## Files

| File | What it does |
|------|--------------|
| `main.jsx` | Entry point: renders `App` inside `BrowserRouter`, `AuthProvider` and `NotifyProvider` (in that order, under `React.StrictMode`) and imports the styles. |
| `features/` | One folder per screen area: `account`, `admin`, `catalog`, `editor`, `exam`, `imports`, `practice`, `question-form`, `review`, `voice`. |

The other folders have their own READMEs: [app/](app/README.md), [shared/](shared/README.md), [domain/](domain/README.md), [styles/](styles/README.md) and [assets/](assets/README.md) and [testing/](testing/README.md) (fakes for tests only, outside the four layers). Some features have one too, for example [features/catalog/](features/catalog/README.md), [features/practice/](features/practice/README.md) and [features/exam/](features/exam/README.md).

## How it works

`main.jsx` wraps the app in the router, the session provider (`shared/session/auth.jsx`: who is signed in, badge counts) and the banner provider (`shared/session/notify.jsx`). `app/App.jsx` shows the loading screen or a spinner while the session is unknown, the login page when nobody is signed in, and the routes below once someone is. Every route change is reported as a page view, and an error boundary shows a message instead of a blank page and resets when the path changes.

All routes are defined in `app/App.jsx` and sit behind sign-in:

| Path | Screen | Notes |
|------|--------|-------|
| `/` | `features/catalog/Home` | Provider list and exam search. |
| `/:providerSlug` | `features/catalog/ExamList` | Exams of one provider, grouped by level. |
| `/:providerSlug/:examSlug` | `features/catalog/ExamLanding` | Exam page: progress, PDFs, links to practice and exam mode. |
| `/:providerSlug/:examSlug/questions` | `features/practice/ExamRunner` | Practice, filters and options kept in the URL. |
| `/:providerSlug/:examSlug/exam` | `features/exam/ExamMode` | Timed exam: setup, running, self-check, result. |
| `/:providerSlug/:examSlug/new` | `features/editor/QuestionEditor` | Add a question. |
| `/:providerSlug/:examSlug/questions/:questionId/edit` | `features/editor/QuestionEditor` | Edit a question. |
| `/import` | `features/imports/Imports` | List of imports and the upload. |
| `/import/:jobId` | `features/imports/ImportJob` | One import: details, progress, review, commit. |
| `/review` | `features/review/ExamMaintenance` | Maintainers' hub, tab in the query string. |
| `/flags` | `features/review/MyFlags` | The person's own flags and answers. |
| `/settings` | `features/account/Settings` | Appearance, preferences, connected assistants. |
| `/admin` | `features/admin/Admin` | Admins only; others see "Only admins can open the admin page." |
| `/voice` | `features/voice/VoicePractice` | Voice practice prototype, admins only. |
| `/panel` | redirect | Goes to `/admin`. |
| anything else | message | "Page not found." |

React Router matches by specificity, so `/import` and `/review` win over `/:providerSlug`; a provider cannot use those slugs.

## Tests

Vitest runs the `*.test.js` and `*.test.jsx` files next to the code they test: `docker compose exec frontend npm test`. `architecture.test.js` reads every source file, resolves its relative imports and fails on an import that breaks the rules above and on a stray file at the top level.
