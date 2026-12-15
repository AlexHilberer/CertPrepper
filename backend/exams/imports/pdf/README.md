# imports/pdf

Turns an uploaded PDF of your own notes or questions into candidate questions for the import review.

## Purpose

This package reads a PDF of your own notes or questions (for example from Udemy) into candidates. Such PDFs can be long (hundreds of pages), differ in layout, may have no text layer at all, and let questions, case studies and answers straddle page breaks. The pipeline renders the pages, lets a multimodal model read overlapping windows of pages into structured items, joins the items deterministically into whole questions, looks up missing answers, converts each question into the public question format, sorts the questions into areas and hands the result to the shared staging step of the import. The worker (`manage.py process_imports`) runs it; nothing here is called from a request.

## Where it fits

Part of the `imports` layer; `imports/jobs/processing.process_document` calls `pdf.job.process_pdf` for a job of kind `pdf`. It imports `core`, `store` (blobs, job records), `ai` (`llm`, `embeddings`, `prompt_text`, `schema`), `questions` (`model_shapes`, `schema`) and `imports.jobs.processing` for `download`, `fail`, `stage_candidates` and `image_prefix`. Only `jobs/processing.py` and the management command `archive_pdfs` import it. The prompts are files in `backend/exams/ai/prompts/` (`extract_system.md`, `extract_examples.md`, `answer_lookup_system.md`, `area_sort_system.md`, `convert_system.md`, `convert_rescue_note.md`), loaded by name.

## Files

| File | What it does |
|------|--------------|
| `answers.py` | Looks up the answer of a choice question that has none, reading pages after (and sometimes before) it; applies the result and notes where it was found. |
| `archive.py` | Keeps the uploaded PDF and what the model read under `archive/<job>/` for debugging; `backfill` archives existing imports. |
| `areas.py` | Sorts questions into a fixed list of area names with one model call per batch. |
| `build.py` | Turns a stitched question into a public-format v2 question: figure crops, direct choice questions, the converter with a rescue pass, kept pictures. |
| `extract.py` | Sends one window of pages (text and images) to the model with a strict schema; stores each window result. |
| `job.py` | The orchestration: `process_pdf` runs every stage, shows progress, collects warnings and token counts, assigns areas and stages the candidates. |
| `prepare.py` | poppler wrappers: page count and limits, page text, page renders, the window plan. |
| `scenario.py` | Moves a scenario that consecutive questions repeat into one scenario panel. |
| `schemas.py` | The strict JSON schemas of a window item and of an answer lookup; loads the extraction and answer prompts. |
| `shots.py` | Loads the worked examples (pictures plus the expected answer) that are sent to the converter as earlier turns. |
| `stitch.py` | Joins the items of overlapping windows into questions and panels, no model involved. |
| `shots/` | Data folder: `shots.json` (18 worked examples, each with tags, an extracted question, its images and the expected converter answer) and the 29 JPEGs they point to (exhibit and answer pictures of hotspot, drag and drop and code questions). Read by `shots.py`. |

## How it works

```mermaid
flowchart TD
    S["download source blob, keep a copy in archive/"] --> P["prepare: pdfinfo checks, then per page<br/>pdftotext + JPEG render -> pages/pNNNN.txt|jpg"]
    P --> W["plan windows: 7 pages, the last 2 repeated"]
    W --> E["extract: one model call per window (deployment pdf)<br/>items: question, panel, noise -> windows/*.json"]
    E --> T["stitch: pick best copy, join cut questions,<br/>attach panels, hoist repeated scenarios"]
    T --> A["answers: lookup call per choice question without answer<br/>(deployment assistant) -> answers/*.json"]
    A --> B["build: crop figures, plain choices directly,<br/>others through the converter (deployment pdf)"]
    B --> R["areas: model sorts into the area list,<br/>embeddings fill the rest"]
    R --> G["stage_candidates -> job status review"]
```

1. **Prepare** (`prepare.py`, `job.read_pages`). `pdfinfo` rejects encrypted files, more than `max_pages` (1,200) pages, and pages with an odd shape (aspect above 4 or area above 4,000,000 points squared). Each page gets its text layer (`pdftotext -layout`) and a JPEG render 1,400 px wide (`pdftoppm`), stored as `<job>/pages/p0001.jpg` and `.txt` (the text only when not empty). Poppler runs with a bare environment and a 300 s timeout per call. A page that fails becomes a warning; if every page fails the job fails. Model results are stored per window and per answer lookup, so a retry reuses finished work. A scan-only PDF works but costs the most tokens, because every page goes to the model as an image; pages above the aspect and area limits are refused so rendering cannot exhaust the worker's memory.
2. **Windows** (`plan_windows`). Windows of 7 pages (`window_pages`) that repeat the last 2 pages of the previous one (`window_overlap`), so a question cut by a page break appears whole in at least one window.
3. **Extract** (`extract.py`). One call per window to the `pdf` deployment (`FOUNDRY_PDF_DEPLOYMENT`, low effort, strict schema `WINDOW_SCHEMA`) with the text and the render of every page. Each item has a kind (`question`, `panel`, `noise`), number, stem, options, site answer and community answer with its share, explanation, topic, question type, completeness (`complete`, `starts_before`, `cut_after`, `both`), pages, figures (page, normalised box, role `exhibit`, `answer` or `other`), confidence and issues. Two attempts; a finished window is stored (`<job>/windows/0001-0007.json`) and reused by a rerun. A window that fails gives a warning and the other windows continue. Up to `workers` (6) calls run at once.
4. **Stitch** (`stitch.py`). Keyed by topic and number, the best copy wins (complete first, then most text, options, figures and an answer) and missing answer fields are filled from the other copies. A number-less fragment after a cut question is joined to it; an answer-only fragment fills the previous question's answer; running text after a panel extends the panel. Questions name their case study in `case_study`. Panels are matched by their first 80 characters or title. The pages of every copy are unioned into the question's `pages`. Questions still cut get the issue "looks cut off". `hoist_scenarios` (`scenario.py`) then turns an opening that two or more consecutive questions share (at least 2 blocks and 150 characters, 90 percent block overlap, each question keeping at least one own block) into a scenario panel titled from its first words.
5. **Answers** (`answers.py`). For every choice question with no answer and no answer picture, one call per question to the `assistant` deployment (`FOUNDRY_ASSISTANT_DEPLOYMENT`): it reads the question's pages plus 2 after, and while the model says `needs_more_pages` it widens by 2 up to 6 pages after the question (`needs_earlier_pages`: up to 2 before), at most 8 pages per call. The model is told to work on that one question only. Results are stored per question (`<job>/answers/`) and fill only empty fields; a miss adds "No answer was found in the PDF."; a failed lookup is a warning.
6. **Build** (`build.py`). First every figure is cut from its page render (`crop`): the model's box plus a 3 percent and 2.5 percent margin, then widened on each side where ink runs on beyond the box, stopping at the first clean gap or after 12 percent of the page (`grow_box`), saved as JPEG quality 90; a box that makes no sense gives the whole page. A question the model typed as multiple choice with at least two options and a usable answer becomes a plain `choice` question directly (exhibit pictures appended; when the community prefers another answer than the site by at least 60 percent, the community answer is used and a note says so). Everything else goes to the converter (`questions/model_shapes.CONVERT_SCHEMA`, `pdf` deployment, medium effort) with worked examples from `shots/`: first pass with the examples of its type (dropdown, drag and drop, statements) plus counter-examples, and a second pass with all examples, a rescue note and up to 2 repair rounds when the first result is reveal-only or fails `shape_problems`. `better` keeps the valid or the non-reveal attempt. The model says which pictures stay (`keep_images`): exhibits go into the question text, answer-role pictures of a reveal-only question next to its written answer, a reveal whose answer is only a picture gets that picture automatically with a note. The result is a question of the public format v2 with `notes`, `case_study`, `area` (the model's topic), `source_number`; boilerplate is stripped from its text. A conversion that raises becomes a reveal question with a note.
7. **Areas** (`job.assign_areas`, `areas.py`). For an existing exam the questions are sorted into its areas; for a new exam into the area list the uploader gave (required for PDFs); with no list, topics named in the PDF become areas when there are 1 to 12 of them, else one area "General". The model decides in batches of 40 (enum schema); embeddings (`FOUNDRY_EMBEDDINGS_DEPLOYMENT`) fill in what it skipped, and the first listed area is the last resort.
8. **Stage** (`jobs.processing.stage_candidates`, with `v2=True` and the source pages of every question). Number-less items that look like questions are converted too (with an issue); other loose fragments become reveal candidates with a note. The job ends in `review`, or `failed` with the reason (`No questions were found in the PDF.`, a poppler error, an unrecoverable model error). Token counts are added to the job (`tokens_in`, `tokens_out`).

**Figure pictures and the wide copy.** Besides the cut figure (`<job>/images/<sha1>.jpg`), `figures_of` keeps a roomier cut of the same page (20 percent of the page extra on each side, quality 85) and a record `<job>/wide/<figure image>.json` `{image, box}` (`store/import_files.wide_blob`) telling where the figure lies in it. At commit `jobs/commit.publish_wide` copies the roomy picture to `uploads` and stores the crop record beside the permanent figure (`store.images.store_crop_source`). While the import is still in review, `GET /api/crop-source/?url=<staged link>` returns the roomy picture's staged link and the box so the crop editor can widen or move the crop; `POST /api/uploads/` with `original` and `box` makes the staged original permanent (`media.uploads.permanent_copy`) and records the new crop. After commit the same endpoint works from the stored record.

**Source pages.** Each candidate keeps the pages it was read from (`ImportItem.pages`: model-reported pages per item, unioned by stitch, filtered to pages that exist). `GET /api/imports/<job>/pages/<n>/` serves a page render to the owner or an admin; commit copies the pages of added questions to `uploads/sources/` for the reviewers.

**Archive.** `archive.keep_source` copies the PDF to `imports/archive/<job>/source.pdf` with `upload.json`; at the end of every run `keep_results` copies `windows/`, `answers/` and `outcome.json` there. Deleting an import never touches the archive and nothing in the app reads it; archive failures only log. `manage.py archive_pdfs` backfills existing imports.

## Interfaces

- Entry point: `job.process_pdf(job)` (job already claimed), from `jobs/processing.process_document`.
- Blobs in container `imports`: `<job>/pages/pNNNN.jpg|txt`, `<job>/windows/<first>-<last>.json`, `<job>/answers/<topic hash>-<number>.json`, `<job>/images/<sha1>.jpg`, `<job>/wide/<image>.json`, `archive/<job>/...`.
- Settings (`[pdf]` in `backend/config/system.toml`): `window_pages`, `window_overlap`, `answer_lookahead_pages`, `answer_lookbehind_pages`, `answer_lookahead_step`, `answer_lookup_max_pages`, `max_pages`, `render_width`, `tool_timeout_seconds`, `workers`, `max_page_aspect`, `max_page_area`, `topic_limit`, `areas_batch`, `areas_snippet_chars`, `scenario_*`. Environment: `FOUNDRY_ENDPOINT`, `FOUNDRY_PDF_DEPLOYMENT`, `FOUNDRY_ASSISTANT_DEPLOYMENT`, `FOUNDRY_EMBEDDINGS_DEPLOYMENT`.
- Needs the poppler tools (`pdfinfo`, `pdftotext`, `pdftoppm`) and Pillow; the agent image and the dev backend image include them.

## Tests

`backend/exams/tests/imports/test_pdf_prepare.py`, `test_pdf_stitch.py`, `test_pdf_areas.py`, `test_pdf_crop.py`, `test_pdf_shots.py`, `test_pdf_job.py` (with `pdf_samples.py` fixtures and the fake model). Run `docker compose exec backend python manage.py test exams.tests.imports --parallel 4`.
