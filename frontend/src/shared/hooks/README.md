# hooks

Reusable React hooks for loading data, running user actions with error and banner reporting, popovers, media queries, debounced values, the theme and leave warnings.

## Purpose

The hooks keep screens short. Several have a small pure helper file next to them so the logic can be tested without React.

## Where it fits

Part of `shared/`; it imports only `shared/` (`lib/`, `session/`) and React. `domain/`, `features/` and `app/` use it.

## Files

| File                    | What it does                                                                                                                                                                                                                                      |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `action.js`             | Pure core of `useAction`: `errorMessage` (readable text of anything thrown), `attempt` (runs a task, returns `{ ok, value }` or `{ ok: false, error }`, keeping the `fields` of an API error) and `fieldsOf` (per-field messages, or `{ form }`). |
| `debounce.js`           | `createDebouncer`: calls a callback with the last value once calls have been quiet for a delay; `cancel` drops a pending call.                                                                                                                    |
| `fetchState.js`         | The three states of `useFetch`: loading, succeeded, failed (a failure keeps the previous data).                                                                                                                                                   |
| `focusZone.js`          | `enterFocusZone(root)`: sets `data-zone="focus"` and returns the leave function; the mark stays until the last holder left.                                                                                                                       |
| `latest.js`             | `createLatest`: hands out a check per request that turns false once a newer request started or `cancel` was called.                                                                                                                               |
| `loadingLeader.js`      | `spinners`: tells which of the spinners on screen is the first one, so `Status` shows only that one; `createLeader` is the testable core.                                                                                                         |
| `maintained.js`         | `maintainedExams`: the exams a person maintains (admins: all), narrowed by an optional predicate.                                                                                                                                                 |
| `staleKey.js`           | Pure core of `useIsStale`: `trackLoaded` remembers the query key the data on screen answers, `isStale` tells whether it is an older one.                                                                                                          |
| `useAction.js`          | Wraps an async function so a failure becomes `error` instead of an unhandled rejection, with optional banners.                                                                                                                                    |
| `useClampedPage.js`     | Moves to the last page once the data shows the current page is past the end.                                                                                                                                                                      |
| `useDebouncedValue.js`  | A value as it was `delay` ms ago without a newer change.                                                                                                                                                                                          |
| `useFetch.js`           | Runs a loader when its dependencies change or `reload()` is called.                                                                                                                                                                               |
| `useIsStale.js`         | True while the data of a `useFetch` still answers an older key than the current one.                                                                                                                                                              |
| `useFocusZone.js`       | While active, marks the page as a learning page, so the dark theme drops its loud effects (see `styles/README.md`).                                                                                                                               |
| `useLeaveWarning.js`    | While active, closing or reloading the tab asks for confirmation.                                                                                                                                                                                 |
| `usePagedList.js`       | A server-paged list kept in the query string (`useUrlParams`): reads a page, hides and restores items with optimistic bookkeeping, clamps the page, exposes `isSwitching` and `pageCount`.                                                        |
| `useMaintainedExams.js` | `{ mine, all, isLoading, error, isLoaded }` from `api.allExams`; `mine` is what the person maintains, narrowed by `filter`.                                                                                                                       |
| `useMediaQuery.js`      | Whether a CSS media query currently matches, live.                                                                                                                                                                                                |
| `useUrlParams.js`       | The query string as list state: `get`, `getAll`, `update` of params (back to page 1) and the `q` search box (on submit or after a delay).                                                                                                         |
| `usePopover.js`         | Open state for a dropdown: closes on an outside pointer press and on Escape, focus returns to the trigger.                                                                                                                                        |
| `usePollWhile.js`       | Calls a function every interval while a flag is on, waiting for it to finish; a failed call is tried again next round.                                                                                                                            |
| `useTheme.js`           | The colour theme: the person's choice (`auto`, `dark`, `light`) and the theme it resolves to; all users of the hook stay in step.                                                                                                                 |

## How it works

- `useFetch(load, dependencies)` returns `{ data, error, isLoading, reload }`. Each request gets a check from `createLatest`, so the answer of an older request never replaces a newer one. Staleness is judged by request order, not by arguments, so every value the loader uses belongs in `dependencies`. When a refresh fails, the last good `data` stays and `error` is set, so a screen does not go blank; pair it with `shared/ui/Status` (`<Status fetch={x} />`).
- `useIsStale(data, key)` and `usePagedList().isSwitching` let a list hide its old rows and show a spinner while a new filter, search or page loads. A reload after an action keeps the key, so the list updates in place.
- `useAction(fn)` returns `{ run, clearError, isBusy, error, fields }`. `fields` feeds `Field error` props (`{ form }` for a failure that is not about a field); `run` resolves to `true` when `fn` worked and never rejects. The latest options and function are kept in a ref, so a changing closure never restarts a running action.
- `useAction({ label, success, slowAfter, slowText }, fn)` also reports in banners: `label` names the action (a failure says "<label> failed: <reason>"), a slow action says so after `slowAfter` ms (default 4000, or never with `slowAfter: null`), and `success` is the text, or a function of the result, shown when it worked. Without `label` and `success` nothing is reported. The banners come from `session/notify.jsx` and are drawn by `app/Banners.jsx`.
- `useTheme()` stores the choice in `localStorage['theme']` through `lib/theme.js`, sets `data-theme` on `<html>`, follows the system's `prefers-color-scheme` through `useMediaQuery` and listens to a `theme:change` window event, so the app bar toggle and Settings stay in step.
- `usePopover({ onKeyDown })` returns `{ isOpen, toggle, close, container }`; `container` goes on the element that holds the trigger and the panel. The trigger carries `aria-expanded` so Escape can return focus to it.

## Tests

The pure helpers have tests next to them (`action.test.js`, `debounce.test.js`, `fetchState.test.js`, `latest.test.js`, `maintained.test.js`, `staleKey.test.js`); the hooks themselves are exercised through the screens and the [uicheck](../../../uicheck/README.md) scripts. Run `docker compose exec frontend npm test`.
