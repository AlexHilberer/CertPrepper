# Frontend

The CertPrepper web app: a Vite and React 18 single-page app in plain JavaScript that talks only to the Django API under `/api/`.

## Purpose

People practise certification exams, sit timed exam mode, review and edit questions, import question banks and administer the catalogue here. The app has no backend of its own and no TypeScript.

## Where it fits

The browser loads the app from the Vite dev server (compose service `frontend`, port 5173) or, in production, from any static host in front of the API; an edition can add a sign-in the host handles (see [src/shared/edition](src/shared/edition/README.md)). The code lives in [src/](src/README.md); browser checks that drive the real screens are in [uicheck/](uicheck/README.md).

## Files

| File               | What it does                                                                                                                                     |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------ |
| `package.json`     | Scripts, dependencies and dev dependencies.                                                                                                      |
| `vite.config.js`   | Vite config: the React plugin, file polling for Docker bind mounts, the dev proxy to the backend and the link preview tags.                                            |
| `linkPreview.js` | The Open Graph tags (title, description, brand image) that `vite.config.js` puts into `index.html`; `linkPreview.test.js` tests them. |
| `tools/` | `og-images.mjs` redraws the link preview images in `public/` from the logo components. |
| `index.html`       | The single HTML page: sets the colour theme before first paint, pings `/api/health/` to wake a sleeping API, mounts `src/main.jsx` into `#root`. |
| `Dockerfile`       | Dev image (node 20): `npm ci`, copy the sources and run the dev server on 0.0.0.0:5173.                                                          |
| `.prettierrc.json` | Prettier settings: 120 columns, single quotes, semicolons, trailing commas, no parentheses around a single arrow argument.                       |
| `public/`          | Files copied as they are into the build: `favicon.svg`, the link preview images `og-generic.png` and `og-previsionz.png`, and `certprepper-questions-example.zip` (the sample bank linked from the import page).    |

## How it works

- Scripts: `npm run dev` starts Vite, `npm run build` writes the production bundle to `dist/`, `npm test` runs Vitest once.
- Runtime dependencies: `react`, `react-dom`, `react-router-dom` (routing), `marked` and `dompurify` (safe Markdown). The fonts are the `@fontsource` packages of Inter, IBM Plex Sans and IBM Plex Mono (OFL), bundled into the build.
- Dev dependencies: `vite`, `@vitejs/plugin-react`, `vitest`, `jsdom` (the DOM for `RichText.test.jsx` only, selected with `// @vitest-environment jsdom`; other tests run in node).
- Dev proxy: `vite.config.js` sends `/api`, `/media`, `/uploads` and `/exports` to `BACKEND_URL` (default `http://localhost:8000`). A new backend URL prefix needs an entry there, otherwise the browser gets `index.html` back instead of JSON.
- File watching: Vite polls every 300 ms because change events of files replaced by rename do not reach a Docker bind mount.
- Theme bootstrap: the inline script in `index.html` reads `localStorage['theme']` (`light` or `dark`), falls back to `prefers-color-scheme` and sets `data-theme` on `<html>`. That avoids a flash of the wrong theme; `shared/hooks/useTheme.js` keeps it in step afterwards.
- Link preview: `linkPreview.js` adds the Open Graph tags (title, description, 1200x630 image of the brand) to `index.html` at build time, so a shared link shows the logo and the name in Teams, Slack and mail. The image address is absolute when `VITE_SITE_URL` is set at build time (the public address of the site, which crawlers need), else relative. The host must serve `index.html` and the images without a sign-in. `node tools/og-images.mjs` redraws the images from the logo components (set `CHROME_BIN` to a Chromium).
- Production build: `npm run build` writes `dist/`; serve it with a host that rewrites unknown paths to `/index.html` and forwards `/api`, `/media`, `/uploads` and `/exports` to the backend. Security headers (nosniff, frame deny, referrer policy, a content security policy that allows this site only) belong to that host; the inline theme script in `index.html` needs a `script-src` hash or nonce.
- Dependency changes: regenerate the lockfile with `npm install --package-lock-only` in a node:20 container, rebuild the image and recreate the container with `docker compose up -d --force-recreate -V frontend`, because the anonymous `node_modules` volume keeps the old modules otherwise.
- Formatting: sources are formatted with Prettier 3.3.3 (`docker run --rm --user $(id -u):$(id -g) -e HOME=/tmp -v "$PWD/frontend":/app -w /app node:20 npx --yes prettier@3.3.3 --write "src/**/*.{js,jsx}" "uicheck/*.js"`). CSS is left as written.

## Interfaces

- Environment: `BACKEND_URL` (dev proxy target), and at build time `VITE_BRAND` (`previsionz` shows the Previsionz logo, anything else the generic CertPrepper logo) `VITE_SITE_URL` (the public address of the site, for the link preview image) and `VITE_EDITION` (the module of `src/shared/edition/` to use; default `local`).
- The app expects the JSON API at `/api/`, images at `/api/media/` and `/api/uploads/`, and PDFs at `/api/exports/`.

## Tests

Vitest tests sit next to the files they test (`*.test.js` and `*.test.jsx`). Run them with `docker compose exec frontend npm test`. `src/architecture.test.js` also checks the import rules between the source folders. Screen-level checks run in a browser through `uicheck/run.sh`.
