# Frontend

The CertPrepper web app: a Vite and React 18 single-page app in plain JavaScript that talks only to the Django API under `/api/`.

## Purpose

People practise certification exams, sit timed exam mode, review and edit questions, import question banks and administer the catalogue here. The app has no backend of its own and no TypeScript.

## Where it fits

The browser loads the app from the Vite dev server (compose service `frontend`, port 5173) or, in Azure, from a Static Web App. The Static Web App also signs people in and forwards `/api` calls to the Django Function. The code lives in [src/](src/README.md); browser checks that drive the real screens are in [uicheck/](uicheck/README.md).

## Files

| File               | What it does                                                                                                                                                              |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `package.json`     | Scripts, dependencies and dev dependencies.                                                                                                                               |
| `vite.config.js`   | Vite config: the React plugin, file polling for Docker bind mounts, and the dev proxy to the backend.                                                                     |
| `index.html`       | The single HTML page: sets the colour theme before first paint, pings `/api/health/` to wake a sleeping API, mounts `src/main.jsx` into `#root`.                          |
| `Dockerfile`       | Dev image (node 20): `npm ci`, copy the sources and run the dev server on 0.0.0.0:5173.                                                                                   |
| `.prettierrc.json` | Prettier settings: 120 columns, single quotes, semicolons, trailing commas, no parentheses around a single arrow argument.                                                |
| `public/`          | Files copied as they are into the build: `favicon.svg`, `staticwebapp.config.json` and `certprepper-questions-example.zip` (the sample bank linked from the import page). |

## How it works

- Scripts: `npm run dev` starts Vite, `npm run build` writes the production bundle to `dist/`, `npm test` runs Vitest once.
- Runtime dependencies: `react`, `react-dom`, `react-router-dom` (routing), `marked` and `dompurify` (safe Markdown), `@microsoft/applicationinsights-web` (page views and errors, loaded only when a connection string was built in). The fonts are the `@fontsource` packages of Inter, IBM Plex Sans and IBM Plex Mono (OFL), bundled into the build.
- Dev dependencies: `vite`, `@vitejs/plugin-react`, `vitest`, `jsdom` (the DOM for `RichText.test.jsx` only, selected with `// @vitest-environment jsdom`; other tests run in node) and `@azure/static-web-apps-cli` (uploads `dist/` on deploy).
- Dev proxy: `vite.config.js` sends `/api`, `/media`, `/uploads` and `/exports` to `BACKEND_URL` (default `http://localhost:8000`). A new backend URL prefix needs an entry there, otherwise the browser gets `index.html` back instead of JSON.
- File watching: Vite polls every 300 ms because change events of files replaced by rename do not reach a Docker bind mount.
- Theme bootstrap: the inline script in `index.html` reads `localStorage['theme']` (`light` or `dark`), falls back to `prefers-color-scheme` and sets `data-theme` on `<html>`. That avoids a flash of the wrong theme; `shared/hooks/useTheme.js` keeps it in step afterwards.
- `public/staticwebapp.config.json` holds:
  - the single-page fallback, which rewrites to `/index.html` except for `/api/*`, `/.auth/*`, `/assets/*` and static files;
  - the custom Entra sign-in provider (`__ENTRA_TENANT_ID__` is replaced in `dist/` at deploy time);
  - `globalHeaders`: nosniff, frame deny, referrer policy, camera and geolocation off, microphone for this site only, and a `Content-Security-Policy-Report-Only` header.
- The content security policy is report-only: browsers log violations to the console and block nothing. It allows only this site and Application Insights (the fonts come from this site, so no font provider is contacted), and `script-src` carries the SHA-256 of the inline theme script, so editing that script means recomputing the hash. Renaming the header to `Content-Security-Policy` enforces it.
- Production build: `deployment/azure/deploy.sh frontend` runs `npm run build` with `VITE_APPINSIGHTS_CONNECTION_STRING` taken from the Terraform output (unset locally, so analytics stay off), fills in the tenant id and uploads `dist/` with the Static Web Apps CLI.
- Dependency changes: regenerate the lockfile with `npm install --package-lock-only` in a node:20 container, rebuild the image and recreate the container with `docker compose up -d --force-recreate -V frontend`, because the anonymous `node_modules` volume keeps the old modules otherwise.
- Formatting: sources are formatted with Prettier 3.3.3 (`docker run --rm --user $(id -u):$(id -g) -e HOME=/tmp -v "$PWD/frontend":/app -w /app node:20 npx --yes prettier@3.3.3 --write "src/**/*.{js,jsx}" "uicheck/*.js"`). CSS is left as written.

## Interfaces

- Environment: `BACKEND_URL` (dev proxy target) `VITE_APPINSIGHTS_CONNECTION_STRING` and `VITE_BRAND` (both build time; `previsionz` shows the Previsionz logo, anything else the generic CertPrepper logo).
- The app expects the JSON API at `/api/`, images at `/api/media/` and `/api/uploads/`, and PDFs at `/api/exports/`.

## Tests

Vitest tests sit next to the files they test (`*.test.js` and `*.test.jsx`). Run them with `docker compose exec frontend npm test`. `src/architecture.test.js` also checks the import rules between the source folders. Screen-level checks run in a browser through `uicheck/run.sh`.
