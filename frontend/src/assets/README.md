# assets

Static files that Vite bundles into the app: the provider logos.

## Purpose

Holds one SVG logo per certification provider so the catalogue can show it without an upload.

## Where it fits

This folder contains no code. `features/catalog/ProviderLogo.jsx` is the only file that reads it. Files that must be served unchanged (the favicon, the example ZIP) live in `frontend/public/`.

## Files

| File | What it does |
|------|--------------|
| `providers/` | One SVG logo per provider, named `<provider-slug>.svg`: `amazon`, `anthropic`, `cisco`, `comptia`, `databricks`, `dbt-labs`, `google`, `hashicorp`, `istqb`, `microsoft`, `nvidia`, `oracle`, `scrum`, `snowflake`. |

## How it works

`ProviderLogo` loads every `providers/*.svg` at build time with `import.meta.glob(..., { eager: true, query: '?url' })` and maps the file name (the provider's slug) to the bundled URL. For a provider it picks, in order:

1. the `logo_url` an admin uploaded (stored in the `uploads` container and served at `/api/uploads/`);
2. the bundled file of the same slug;
3. a round badge with the provider's first letter.

A new provider's logo is added by dropping `<slug>.svg` here; no code change is needed. The file name must equal the slug exactly. Logos appear on both the dark and the light theme, so the artwork must be readable on both backgrounds.

The logo is decorative: the image has an empty `alt` and the letter badge is `aria-hidden`.

## Interfaces

- Input: the provider object from the API (`slug`, `logo_url`, `name`), passed as the `provider` prop.
- Used by `ExamList` and `ExamLanding` in `features/catalog/`.
- Output: an image URL, or the letter badge when neither source has a logo.
- Vite resolves the `?url` import to a hashed file name in the production build, so the URL is never written by hand.

## Tests

There are none; the logo lookup is exercised through the catalog screens and the [uicheck](../../uicheck/README.md) scripts.
