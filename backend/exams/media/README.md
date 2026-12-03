# Media

Moving files in and out of the blob storage on behalf of signed-in users.

## Purpose

The area uploads pictures for questions and logos, remembers where a cropped picture was cut from, and streams stored files (question pictures, uploads, import pictures and page renders, PDFs) back to the browser. Blob names are never exposed directly; every file is served behind the app's sign-in.

## Where it fits

It is the top level of [`exams/`](../README.md), above `assistants`. It imports `core`, `store`, `accounts` (`login_required`) and `exports` (to name a downloaded PDF). Only `urls.py` imports it.

## Files

| File | What it does |
|------|--------------|
| `blobs.py` | The streaming views (`media`, `uploads`, import images and pages, exports) and the path safety check. |
| `uploads.py` | `POST /api/uploads/` (an image to the `uploads` container, with an optional crop record) and `GET /api/crop-source/`; `readable_job(user, job_id)` is the one check that an import job belongs to the user or the user is an admin (shared with `blobs.py`). |
| `urls.py` | Routes of the upload, the crop source lookup and every streamed file. |

## How it works

```mermaid
flowchart LR
    Browser -->|"GET /api/uploads/path"| Login{"signed in?"}
    Login -->|no| Redirect["redirect to /"]
    Login -->|yes| Rule{"may read this path?"}
    Rule -->|no| NotFound["404"]
    Rule -->|yes| Safe{"is_safe_path"}
    Safe -->|no| NotFound
    Safe -->|yes| Blob[("blob container")]
    Blob --> Stream["stream with Content-Length"]
```

**Upload.** `POST /api/uploads/` takes a multipart `image`. The type is detected from the first bytes (PNG, JPEG, GIF, WebP; SVG is refused because it can carry scripts) and the size is limited to 5 MB. The file is stored as `questions/<random hex>.<ext>` in the `uploads` container and the answer is `{url: "/api/uploads/questions/<name>"}`.

**Crop records.** A figure cut from a larger picture can be widened later, so the upload may carry `original` (a link to a picture of this app: `/api/uploads|media/...` or a staged import picture `/api/imports/<job>/images/<name>`) and `box` (`x,y,width,height` in pixels, each 0 to 100,000). The record `{original, box}` is stored next to the picture as `<name>.crop.json`. When the original is a staged import picture, its bytes are first copied into `uploads` so the original outlives the import; the import must be visible to the person (owner or admin, not being deleted). `GET /api/crop-source/?url=<picture link>` returns `{original, box}` for an upload that has a record, for a staged import picture the record kept in the import (`<job>/wide/<name>.json`), and `{}` otherwise.

**Streaming.** `stream(container, path)` opens a blob, answers with `Content-Length` and `Cache-Control: private, max-age=86400`, and a 404 for a missing blob. `is_safe_path` refuses empty segments, `..`, backslashes and control characters before storage is asked. All views need a sign-in; an unauthenticated request is redirected to `/`.

**Export PDFs.** `serve_export` streams a PDF to any signed-in user, except one built for an `owner` (the person's own unverified questions), which only that person and admins get (others 404).

**Source page copies.** The `uploads` container also holds the source page copies of unverified PDF questions (`sources/<exam>/<number>/`); they are deleted when the question is verified or deleted.

## Interfaces

All under `/api/`:

| URL | Container | Who |
|---|---|---|
| `POST uploads/` | `uploads` | any signed-in user |
| `GET crop-source/?url=` | `uploads`, `imports` | signed in; import records only for the import's owner or an admin |
| `GET media/<path>` | `media` (exam source images, logos) | signed in |
| `GET uploads/<path>` | `uploads` (user pictures, source page copies) | signed in; `sources/<exam>/...` pages need that exam's maintainer or an admin, `*.crop.json` any maintainer or an admin (else 404) |
| `GET imports/<job>/images/<name>` | `imports` | owner of the import or admin |
| `GET imports/<job>/pages/<n>/` | `imports` (PDF page render, jpg) | owner of the import or admin |
| `GET exports/<provider>/<exam>/<key>.pdf` | `exports` | signed in; filename `<code>_<variant>_<date>.pdf` |

Links stored in questions use `MEDIA_URL = /api/media/` and `UPLOAD_URL = /api/uploads/` from the settings. The frontend dev server proxies `/api`, `/media`, `/uploads` and `/exports` to the backend (`frontend/vite.config.js`).

## Tests

`../tests/media/` covers uploads, crop records and file streaming.

```bash
docker compose exec backend python manage.py test exams.tests.media --parallel 4
```
