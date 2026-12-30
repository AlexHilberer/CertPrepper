# Admin feature

The admin page: statistics, activity, catalog, PDF exports, backups, users and the trash, for people with the admin role.

## Purpose

The admin page, for people with the admin role: statistics, the activity log, the catalog (providers, exams, levels, areas), the PDF exports, the backups, users and roles, and the list of deleted items. What maintainers may do for their own exams (verifying, flags, case studies, areas) lives in the review feature, not here.

## Where it fits

A feature folder of the frontend. It imports `shared/` and `domain/` (`AreaEditor`, `ConfirmDeleteDialog`, `NewExamDialog`, `NewProviderDialog`, `QuestionPanel`, `exportOptions`, `questionTypes`). It imports no other feature. It is routed at `/admin` (`Admin`, in `app/App.jsx`), which shows "Only admins can open the admin page." to anyone else; the server checks the role again on every call. The tab is in the URL: `/admin?tab=catalog` (the overview has no parameter); an unknown tab opens the overview.

## Files

| File                       | What it does                                                                                                                                                                                                                                    |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `Admin.jsx`                | The page: title, tabs, and the active tab's component; a counter makes the other tabs reload after a change.                                                                                                                                    |
| `adminTabs.js`             | Tab list (Overview, Activity, Catalog, PDFs, Backups, Users, Deleted) and reading the tab from the URL.                                                                                                                                         |
| `adminHelp.js`             | The texts behind the "?" tips: roles, unsaved catalog changes, PDF variants, backups, the trash, activity filters.                                                                                                                              |
| `AdminSection.jsx`         | An admin card with a heading row (title, search box, main buttons); used by Catalog and PDFs.                                                                                                                                                   |
| `CollapsibleRow.jsx`       | A `details` row for a provider or exam: name, meta and actions in the summary.                                                                                                                                                                  |
| `useCounter.js`            | A number that goes up on every `bump()`, so children reload when something else changed.                                                                                                                                                        |
| `Overview.jsx`             | Totals (users, questions, verified, waiting), the 12-week activity chart, top contributors and reviewers, review queue, providers.                                                                                                              |
| `ActivityChart.jsx`        | The weekly activity chart drawn as SVG; it scrolls sideways below 640px, the tooltip also opens on touch and stays inside the chart.                                                                                                            |
| `chartScale.js`            | Rounds an axis maximum to 1, 2 or 5 times a power of ten.                                                                                                                                                                                       |
| `ActivityLog.jsx`          | The activity log: kind checkboxes shown as chips with icons (plus Select all and Reset), an entry count, entries grouped by day with an icon badge, time and exam code, and "show more"; entries link to where they can be handled.             |
| `activityKinds.js`         | The kinds with their icons (added, verified, imports, flags, PDF builds), the default selection without PDF builds, toggling, and `groupByDay`.                                                                                                 |
| `CatalogManager.jsx`       | Providers and exams: level and retired switch per exam, unsaved changes saved together, new and delete dialogs.                                                                                                                                 |
| `ExamRow.jsx`              | One exam row: level select, retired switch, rename, delete.                                                                                                                                                                                     |
| `RenameExamDialog.jsx`     | Changes an exam's code and title (admins); the address and questions stay.                                                                                                                                                                      |
| `examRename.js`            | The fields of a rename that differ from the saved exam, trimmed; null when nothing changes or a field is empty.                                                                                                                                 |
| `HiddenQuestions.jsx`      | The "Hidden questions" view of the analysis: the questions people hid for themselves, most hidden first, with who hid them.                                                                                                                                                  |
| `UsersAnalysis.jsx` | Admin → Users analysis: a switch between People (sortable table with one column per answer mode, from one request; a person opens the detail) and the hidden questions. |
| `PersonDetail.jsx` | One person: answers per exam and mode, exam attempts and a month table. Practice and card answers carry no dates, so the months show exam attempts, hidden questions and how many exams were last changed. |
| `analysisMonths.js` | Pure helpers: month labels, answer totals and shares, trimming empty months, sorting people. |
| `LevelsEditor.jsx`         | A provider's ordered levels; a rename keeps the exams (`was`), a removed level moves them to Other.                                                                                                                                             |
| `catalogPending.js`        | Merges one exam's change into the pending changes and drops values equal to the saved ones.                                                                                                                                                     |
| `MaintainedExamsField.jsx` | Multi `SearchSelect` grouped by provider that picks the exams a maintainer looks after (Users page); empty means none.                                                                                                                          |
| `ExportsManager.jsx`       | PDF exports per exam: summary chips, build outdated or all; the variant rows come from `domain/exam/VariantTable` (state chips, failure reasons, build one).                                                                                    |
| `useRebuildQueue.js`       | The admin PDF list; queues rebuilds one exam per request and shows the queued PDFs as building at once, polls every 8 s while PDFs are building (never while a reload is still running).                                                                                                                                              |
| `rebuildProgress.js`       | Which exams still need a rebuild, which PDFs a rebuild queues (`queuedKeys`) and showing them as building (`withBuilding`), progress of the queued rebuild, the reducer and the finished message.                                                                                                                                         |
| `Backups.jsx`              | The Backups tab: intro with schedule and target, Back up now (confirm), the request status (polled every 5 s while queued or running), the archive table (date, size, rows, pictures, tier, Download, Delete; a deleted archive leaves the table at once) with the newest marked.           |
| `backupFormat.js`          | `sizeLabel` (bytes as KB/MB/GB), `stampLabel`, `ageLabel` and `requestStatus` (text, tone, active) for the backups.                                                                                                                             |
| `UsersTable.jsx`           | Users with last activity, role select, maintained exams, save and delete.                                                                                                                                                                       |
| `userDraft.js`             | Whether the role or the maintained exams differ from the saved user.                                                                                                                                                                            |
| `DeletedItems.jsx`         | Deleted questions, exams and providers (one `DeletedTable` each) with Restore and Delete for good (`PurgeDialog`: typed confirmation for exams and providers), and a preview of a deleted question (the list holds the newest 200 and says so). |

## How it works

```mermaid
flowchart TB
  admin["Admin.jsx: tab from ?tab="] --> overview[Overview]
  admin --> activity[ActivityLog]
  admin --> catalog["CatalogManager + AreasPanel"]
  admin --> pdfs[ExportsManager]
  admin --> backups[Backups]
  admin --> users[UsersTable]
  admin --> deleted[DeletedItems]
  catalog -->|"changed()"| counter[useCounter]
  deleted -->|"changed()"| counter
  counter -->|"version"| overview
  counter -->|"version"| users
```

- Overview reads `GET /api/admin/stats/`. Activity reads `GET /api/admin/activity/?kind=&limit=`; PDF builds are unchecked by default because the weekly rebuild produces many entries.
- A change in the Catalog or Deleted tab bumps a counter (`useCounter`) so the Overview and the Users tab reload. The Catalog tab also holds the Exam areas panel (`AreasPanel`).
- Catalog changes to exams (level, retired) collect in `pending` and are saved together through `PATCH /api/exams/<slug>/`; a rename (code, title) uses the same endpoint at once. Levels go through `PATCH /api/providers/<slug>/` `{levels: [{name, was?}]}`.
- PDFs: the list comes from `GET /api/admin/exports/`; a rebuild is `POST /api/admin/exports/refresh/` with `{mode: outdated|all, exam?}`, sent one exam per request so no request outlasts the 45-second gateway limit.
- Backups: `GET /api/admin/backups/` returns the archives (newest first), the latest request, the schedule and target (and `error` when the store cannot be read); `POST` queues one (409 while one is queued or running), `DELETE .../<stamp>/` removes one (a 404 counts as done), `.../<stamp>/download/` is a plain link, not offered for the Archive tier.
- Users: `PATCH /api/users/<id>/` `{role, maintained_exams}`; `DELETE /api/users/<id>/` removes the account, progress, attempts and MCP tokens but keeps questions, flags, panels and finished imports; the server refuses it for yourself and while the person has an import in progress. With Microsoft sign-in a deleted person is registered again as a plain user on their next request.
- Deleted: everything is a soft delete; restoring and deleting for good are admin only (`/api/admin/deleted/`, `.../restore/`, `.../purge/`).

## Interfaces

Calls `/api/admin/stats/`, `/api/admin/activity/`, `/api/admin/exports/` and `/api/admin/exports/refresh/`, `/api/admin/deleted/*`, `/api/admin/backups/*`, `/api/users/`, `/api/providers/`, `/api/exams/`, `/api/exams/<slug>/areas/`. No browser storage.

## Tests

Vitest tests next to the files: `activityKinds.test.js`, `backupFormat.test.js`, `adminTabs.test.js`, `catalogPending.test.js`, `examRename.test.js`, `chartScale.test.js`, `rebuildProgress.test.js`, `userDraft.test.js`. Run `docker compose exec frontend npm test`. UI checks (`frontend/uicheck/run.sh <name>`, backend with `AUTH_MODE=local`): `activity` (Activity tab at phone widths), `backups` (Backups tab with mocked endpoints), `admin` (deleting a user, which seeds a throwaway local user, the Cases & scenarios list, preview dialog scrolling), `mobile` (admin and catalog tab at phone width), `exam_rename` (rename dialog), `exports` (PDFs tab) and `users_picker` (maintained-exams picker).
