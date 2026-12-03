# uicheck

Browser checks that drive the real screens of the running dev stack with Playwright.

## Purpose

They catch what unit tests cannot: layout at phone width, dialogs that must scroll, dragging, optimistic updates with slow or failing requests, loading and sign-in behaviour, and screens that must look the same after a refactor. Each script prints `PASS` or `FAIL` lines and exits non-zero on a failure. Scripts clean up after themselves.

## Where it fits

Developer tooling next to the frontend. Nothing in the app imports it and it is not part of the build or the test suite.

## Files

| File | What it does |
|------|--------------|
| `run.sh` | Runs one script in the Playwright image against http://localhost:5173 (as the `TEST_USER_*` of `deployment/local/.env`, or as the user given in those variables) and optionally copies the screenshots out. |
| `lib.js` | Shared by every script: `check`, `finish` (closes the browser, prints `ALL PASSED` or `SOME FAILED`, sets the exit code), `run` (exit code 2 on an error), `login`, `open` (browser, context and page logged in as the test user), `makeApi` (`api(method, path, data, headers)` and `csrf`), `importJob` (example ZIP upload, start, wait for review), `overflow` (sideways overflow and the widest offenders), `fits` (no sideways overflow), `until`, `sleep`. |
| `visual.js` | Screenshots of about 20 screens at desktop (1280x900) and phone (390x844) width for before/after comparison. |
| `compare_screens.py` | Compares two folders of `visual.js` screenshots pixel by pixel. |
| `review_flows.js` | Exam maintenance and import review with delayed and failing requests: verify, delete, review decisions, queued bulk and commit. |
| `mobile.js` | Visits the main screens at phone width, reports sideways overflow and the widest offender, saves a screenshot of each. |
| `mobile_widths.js` | Practice page, its settings sheet and the user button at 320, 360, 375, 390 and 412 px. |
| `helper.js` | The question assistant with a stubbed model: paste, apply, undo, chat memory, sessions, the import dialog, phone width. |
| `maintenance.js` | The Questions tab of Exam maintenance: the 3-character rule across exams, search by word and number, the count, the Areas tab, and one problem badge per row (closed and opened). |
| `review_layout.js` | Import review layout: matches and source pages beside the question, the compare dialog side by side, stacking on a phone. |
| `editor_footer.js` | The editor's sticky footer at 320 to 412 px: the user button must not cover Cancel, Save or Save as unverified; in review mode the bar is at most 120 px tall, its buttons do not overlap and the problem count sits outside it. |
| `help_tips_all.js` | Every "?" tip on every screen (`WIDTH`, default 360): small "?" with a 40px tap area, a real touch tap opens the popover fully on screen and on top (nothing covers or clips it), changes nothing else, and an outside tap or Escape closes it. |
| `checks_tab.js` | The Questions tab of Exam maintenance (all exams) at 320 to 390 px: fits the screen, previews and tap-sized checkboxes on every row, a row opens to the whole question, select all, search. |
| `previous_version.js` | A question the verifier changed: the chip and note on the opened row, the side-by-side dialog inside the screen at 320 and 390 px, restoring. Needs a question changed by `verification.apply_proposal` (seed it with `manage.py shell`). |
| `users_picker.js` | Admin > Users with a maintainer who has many long-titled exams at 320 to 390 px: the table fits and the exam list opens inside the screen. Seed a user `uicheck-many` first (role maintainer, several google exams). |
| `pins.js` | Pinning an exam: the pin button on the exam page, the pinned section and the shortcuts on the start page at 320, 390 and 1280 px in light and dark, unpinning. |
| `touch.js` | Touch phone at 360 px: the exam bar stays below the app bar after scrolling, the practice settings fit their sheet, card actions, dialog close buttons and the Questions tab's presets, filters and row controls are at least 40px. Starts and abandons an az-900 exam. |
| `editor.js` | Question editor layout, tooltips and the example offered for each chosen answer option. |
| `own_unverified.js` | The own-unverified switches: only the person's own unverified questions come in, the help tips are there. Needs az-900 questions 9001 (own) and 9002 (another person's), unverified. |
| `breadcrumb_code.js` | The breadcrumb shows the exam code, never the slug, while the exam loads. |
| `export_dialog.js` | The PDF dialog: the unverified choice (none, only mine, all), the build note and Build button; builds nothing. |
| `export_own.js` | The own-unverified PDF end to end through the exporter worker: build, download, outdated after the own question changed. Needs the worker and az-900 question 9001 (own, unverified, area 1, choices with labels). |
| `no_external_requests.js` | No screen asks a host but the site itself, and the fonts load from the site (no font provider). |
| `cards_start.js` | The index cards scope screen: Start at once, no request before the click, a spinner after it, a scope without cards returns with a message. |
| `admin_build.js` | The admin PDFs tab: a Build click shows Building at once although the list reload is slow. |
| `runner.js` | Practice runner: settings popover, the two separate shuffles, answers saved or not. |
| `question_number.js` | The optional question number: off by default, switched on in Settings and the popover, shown in practice, exam and cards. |
| `exports.js` | PDF export UIs at 320 and 1280 px: the exam's Export PDF dialog and the Admin PDFs tab fit, show a download action and variant rows, build buttons are at least 40px. Screenshots `exports-*.png`. |
| `exam_rename.js` | Admin > Catalog at 320 and 1280 px: Rename opens a dialog, a code another exam has is refused with the reason, a new title shows in the row and the address stays, renaming back restores it. |
| `no_underline.js` | Links that look like buttons (start page shortcuts, exam page buttons) are not underlined on hover and the secondary ones change colour instead; ordinary text links still get their underline. |
| `loader.js` | The Previsionz loading screen: shown on every page load for at least 2 s, until the sign-in and the start page data are in, not again on in-app navigation, scaled to phones (320x568 to 844x390 landscape, both themes), the start-up calls made at once, the sign-in method remembered; with a simulated Static Web Apps answer: signed out shows the Entra sign-in at once without loader and API calls, signed in shows the loader. |
| `loader_retry.js` | After the server did not answer (about 70 s), the sign-in page's "Try again" shows the spinner, not the loading screen again; the start page appears afterwards. |
| `backups.js` | Admin > Backups at 320 and 1280 px with mocked endpoints: list, Newest mark, sizes, Archive row without download, Back up now (confirm, queued, done), Delete, a 409 message, 40px buttons, no overflow. Screenshots `backups-*.png`. |
| `docs_screenshots.js` | Imports a synthetic demo exam (the example ZIP as Northwind Learning / DEMO-101, verified) and saves the portfolio PNGs in dark theme (home, mobile-home, practice, exam-mode, study tiles, index cards, statistics, settings, review, admin, import; a few results are recorded first so the study screens have numbers) with the real bank hidden from the lists. Run `SHOTS_OUT=/tmp/shots frontend/uicheck/run.sh docs_screenshots` (with a throwaway admin as `TEST_USER_USERNAME` and `TEST_USER_PASSWORD`, so no results land in a real account), then copy `/tmp/shots/*.png` to `docs/images/`. |
| `admin.js` | Admin and maintenance: the preview dialog scrolls, the Cases & scenarios list, deleting a user. |
| `activity.js` | Admin > Activity at 320, 360 and 390 px: no sideways overflow, filter controls at least 40px tall, toggling a kind changes the list. |
| `imports.js` | Import screens: upload card wording, leave warning, no parallel uploads, list and details layout. |
| `import_dialog.js` | The import review's edit dialog: it scrolls, stays inside the window and shows the assistant (existing exam and new exam). |
| `crop.js` | Picture crop in question text fields. |
| `crop_import.js` | Picture crop inside the import review's edit dialog, for a PDF import with staged pictures. |
| `format.js` | The formatting buttons above question text fields. |
| `continue.js` | At 390 px: after answering az-900 questions 1-3, Continue on the landing page lands on question 4 and `focus` leaves the URL. |

## How it works

```mermaid
flowchart LR
  run["run.sh script"] --> env["TEST_USER_* from .env"]
  run --> ctr["Playwright container, host network"]
  ctr --> lib["lib.js and the script"]
  lib --> web["dev stack: frontend :5173"]
  web --> api["backend with AUTH_MODE=local"]
  lib --> out["PASS/FAIL lines and screenshots"]
```

`run.sh <script>` (name without `.js`):

1. Reads `TEST_USER_USERNAME` and `TEST_USER_PASSWORD` from the repository's `.env`.
2. For `admin` only, first seeds a throwaway local user (`uicheck-temp`) through `manage.py shell` in the backend container.
3. Creates a container from `mcr.microsoft.com/playwright:v1.48.0-jammy` on the host network, with `frontend/public` mounted at `/public` (scripts upload the example ZIP from there), installs `playwright@1.48.0`, copies the script and `lib.js` in and runs it.
4. Passes `U` and `P` (the login), `WIDTH`, `THEME` and `SHOT_DIR=/work` as environment variables, streams the output and removes the container.
5. If `SHOTS_OUT` is set, copies everything the script wrote (screenshots) to that folder.

Requirements: the stack is up (`docker compose up -d`) and the backend uses password sign-in: `AUTH_MODE=local docker compose up -d --force-recreate backend import-worker`. A plain `docker compose up -d --force-recreate backend import-worker` restores the normal mode. The test user needs admin rights because the scripts open Admin and Exam maintenance.

Variables (set them in front of the command):

- `WIDTH`: viewport width, used by `mobile.js` (default 390; 320 is the narrowest phone) and `help_tips_all.js` (default 360).
- `THEME`: `dark` makes `visual.js` use the dark colour scheme, anything else is light (default `light`).
- `SHOTS_OUT`: folder that receives the screenshots.

Screenshot comparison for refactors:

```
SHOTS_OUT=/tmp/before frontend/uicheck/run.sh visual
# change the code, then
SHOTS_OUT=/tmp/after frontend/uicheck/run.sh visual
python3 frontend/uicheck/compare_screens.py /tmp/before /tmp/after 0.05
```

`visual.js` freezes animations and transitions and hides `<time>` elements so runs are comparable. `compare_screens.py` (needs Pillow) counts pixels whose brightness differs by more than 24 and fails when a screenshot differs by more than the tolerance in percent (default 0.05), is missing or has another size.

Test data some scripts need:

- `review_flows.js`, `imports.js`, `import_dialog.js`, `helper.js` and `review_layout.js` create imports from `certprepper-questions-example.zip` and delete them again.
- `crop_import.js` needs an existing PDF import in review whose candidates hold staged pictures (job id `c0ffee0123456789`); every run saves one more crop.
- `visual.js`, `mobile.js` and `runner.js` use the imported bank, for example exam `az-900` of provider `microsoft`.
- `helper.js`, `runner.js`, `review_layout.js` and `review_flows.js` stub API answers with Playwright routes; no model is called.

Timing notes: the all-exams Questions list can take 20 to 40 s on the dev data, so scripts that wait for it use a 60 s timeout. Synthetic drags need one warm-up drag on a fresh page and a tall viewport, because the first drag fires no HTML5 drag events and drops under the sticky app bar miss.
