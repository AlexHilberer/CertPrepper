# Import evaluation

Compares models on the steps of the PDF import that use the PDF model (`MODEL_PDF_DEPLOYMENT`): the window read, the converter and the picture-to-Markdown step. Nothing here runs in production.

## Purpose

An import reads a PDF window by window with a vision model, joins the questions, converts the ones that need it and sorts them into areas. This folder measures how a second model does the same steps against labelled page ranges, so the choice of the PDF model rests on numbers. The result is a report; no setting changes.

## Where it fits

Part of the [imports](../README.md) feature. It calls the same functions as an import (`extract.window_parts` and `ask_window`, `stitch.stitch`, `build.build_question`, `image_text`), but takes the pages from rendered files instead of the blob store, so no database, no blobs and no cached window can leak one model's answer into another's run.

## Files

| File           | What it does                                                                                                           |
| -------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `pages.py`     | Renders a page range of a PDF once (text layer and picture, numbered from 1).                                          |
| `runs.py`      | Reads the windows with a model (the PDF model setting is switched per call), converts questions; tokens, seconds, errors. |
| `steps.py`     | The converter input filter and the picture step on the pictures the window read found.                                  |
| `gold.py`      | Merges two labellers' files: a field counts only where both agree; text similarity and answer comparison.              |
| `score.py`     | Recall, precision and field rates of a stitched read against the merged gold.                                          |
| `report.py`    | Pools ranges, flip rate between repeats, the 5 % band verdict of two models.                                            |
| `tracking.py`  | Logs parameters and numbers (no question text) of a run to MLflow over its REST API.                                    |
| `synthetic/`   | `make.py` builds two invented, image-only test PDFs with long discussions and explanations and their exact gold.       |

## Interfaces

`python manage.py evaluate_import read|score|steps --config config.json --models <deployment> ...`

- `config.json`: `{alias: {file, first, last, split}}`; `split` is `dev` (look at it, tune on it) or `test` (judged once).
- Gold labels are `<alias>.L1.json` and `<alias>.L2.json` (or `<alias>.gold.json` for the synthetic PDFs) in a `gold/` folder next to the config. The PDFs, the labels and the stored reads are third-party content and stay outside the repository.
- `--mlflow <address>` on `score` logs one run per model to the experiment `certprepper-import-evaluation`.
- `read` stores one JSON per model, range and repeat and skips what exists; `score` needs no model; `steps` runs the converter and the picture step of every model on the first read of the first model.
- A run needs the model environment of the backend and no database; set `POSTGRES_DSN` to any value.

## Tests

`exams/tests/imports/test_evaluation.py` covers the merge, the scoring and the model switch with a fake model.
