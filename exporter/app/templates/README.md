# Booklet templates

The Jinja templates and the stylesheet that produce the HTML of an exam booklet.

## Purpose

`document.html.j2` is the whole document (cover, contents, one section per area, appendix). `question.html.j2` holds the macros for one question, its solution and a case study or scenario. `style.css` is the print layout (page size, running header and footer, colours, boxes). `app/render.py` renders them with data prepared by `app/model.py`.

## Where it fits

Part of the exporter worker (see the [exporter README](../../README.md)). `render.py` loads this folder with a Jinja environment and renders `document.html.j2`, which imports `question.html.j2` as `q`. The HTML goes to `pdf.py`, which lays it out with WeasyPrint.

## Files

| File                 | What it does                                                                                                                                                                                                                                                                               |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `document.html.j2`   | The cover (gradient bands, code, title, question count, filter summary), the contents for an area-ordered booklet, one section per area and the appendix; the running header text is written here as a CSS string.                                                                         |
| `question.html.j2`   | Macros `question`, `solution`, `body` (multiple choice, dropdown, drag and drop, statements, reveal), `item_pool`, `target_table`, `statements_table`, `template_box`, `tags`, `panel` and `unit` (an optional inline panel and its question).                                              |
| `style.css`          | `@page` rules (A4, header with code, title and provider, footer with "page N of M", a cover page without them), the blue of the web app (accent `#1559d6`, brand `#1e64fe` and cyan for the cover bands, navy for headings, green for solutions) and the boxes for questions, solutions and panels. |

## How it works

- Delimiters are the Jinja defaults and autoescape is on, so a plain string is escaped by the template. Fragments that went through `app/markup.py` and the blanks of a template are marked safe. The environment uses `StrictUndefined`, so a missing field fails the build.
- A question, its solution and an inline case study or scenario form one `.unit` with `break-inside: avoid`: they stay together when they fit on a page. When they do not fit, the question stays whole and the solution follows; only a question taller than a page splits.
- Case studies and scenarios are placed in the appendix (numbered A.1, A.2, ...; questions point to them with a CSS page reference) or inline before each question that uses them.
- Drag and drop prints lettered items in a box, an optional template with dashed drop zones and a targets table; the solution uses the same table with the correct item. Dropdowns use solid numbered badges, so the two types look different.
- The contents appear only for an area-ordered booklet with more than one section; a random order has one untitled section. Page numbers and the total come from CSS counters.
- The cover bands are two absolutely placed elements, because page backgrounds with sizes are not laid out reliably; highlighted code keeps only token colours.
- Long words wrap anywhere (`overflow-wrap: anywhere`), code keeps its indentation (`white-space: pre-wrap`), images are bounded to 9 cm in height.

### Rules for editing the templates

- Never mark a plain string safe; only output of `markup.py` and `render_template` is safe.
- Own class names must be longer than three letters or contain a hyphen: content may keep only Pygments' short classes, so it can never pick a booklet style.
- Bump `DESIGN_VERSION` in `backend/exams/exports/fingerprint.py` when the look changes, so existing PDFs show as outdated.

## Interfaces

The template receives `exam`, `style`, `logo_path`, `question_count`, `generated`, `summary`, `sections` (each with `entries` and `units`), `appendix`, `appendix_title`, `has_toc`, `solutions` and `explanations`. `app/render.py` and `app/model.py` define these fields; a rename must be made in all three places.

## Tests

`exporter/tests/test_render.py` and `test_export.py` lay out real documents and check placement, page splitting, case studies and scenarios. Run `docker compose exec exporter pytest -q`.
