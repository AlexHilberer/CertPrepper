# LaTeX templates

The two Jinja templates that produce the LaTeX source of an exam booklet.

## Purpose

`document.tex.j2` is the whole document (preamble, styles, placement macros, title page, contents, sections, appendix). `question.tex.j2` holds the macros for one question, its solution and a case study or scenario. `app/render.py` renders them with data prepared by `app/model.py`.

## Where it fits

Part of the exporter worker (see the [exporter README](../../README.md)). `render.py` loads this folder with a Jinja environment and renders `document.tex.j2`, which imports `question.tex.j2` as `q`. The output goes to `compile.py`, which runs LuaLaTeX twice. The templates never see raw user text: every value is either LaTeX produced by pandoc or a string escaped with `latex_escape` or `breakable_escape`.

## Files

| File              | What it does                                                                                                                                                                                                                                                                                                                                                                 |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `document.tex.j2` | Packages and fonts, colours (the blue of the web app: accent `#1559d6`, brand `#1e64fe` and cyan for the cover bands, navy for headings; green for solutions), `tcolorbox` styles (question, solution, case study, code), the placement macros, title page (gradient band, code, title, question count, filter summary panel), contents, one section per area, the appendix. |
| `question.tex.j2` | Macros `question`, `solution`, `body` (multiple choice, dropdown, drag and drop, statements, reveal), `item_pool`, `target_table`, `statements_table`, `template_box`, `tags`, `boxes`, `panel` (appendix) and `inline_panel`.                                                                                                                                               |

## How it works

- Delimiters are not the Jinja defaults, because `{{` and `{%` occur in LaTeX and in question text: blocks are `((* ... *))`, variables `((( ... )))`, comments `((# ... #))`. The environment uses `trim_blocks`, `lstrip_blocks`, no autoescape and `StrictUndefined`, so a missing field fails the build.
- A question is a `questionpart` environment and a solution a `solutionpart`. Each is captured with `NewEnviron` and set into a box so its height is known, then placed by `\flushquestion`:
  - a question and its solution form one unbreakable unit when they fit on a page;
  - otherwise the question stays whole and the solution follows it;
  - only a question taller than a page may split (`TALLQ` is written to the log);
  - a solution taller than a page breaks across pages.
- Case studies and scenarios are placed in the appendix (`casestudy` environment, numbered A.1, A.2, ...; questions point to them by page reference) or inline (`panelpart`). An inline panel shorter than half a page is held back and placed in one unit with the question that follows it; a taller one is placed at once and breaks across pages when it is taller than a page. The "(page N)" pointer exists only for appendix panels.
- Drag and drop prints lettered items in a box, an optional template with dashed drop zones and a targets table; the solution uses the same table with the correct item. Dropdowns use solid numbered badges, so the two types look different.
- The title page lists the filters used (`filter_summary` in `render.py`). The contents appear only for an area-ordered booklet with more than one section; a random order has one untitled section.

### Rules for editing the templates

- Escape every plain string. Single-line fields (options, items, answers) use `breakable_escape`, which also collapses line breaks and lets long words wrap.
- Put a `((* if *))` block on its own lines: directly after a `\label{...}%` line, `trim_blocks` removes the line break and comments out the next line.
- A breakable `tcolorbox` that must break across pages is placed inside the environment that holds `\BODY`; `\questionbody` and `\solutionbody` keep the body for that case.
- Terminate control words before template values (`\enspace{}((( x )))`), or the value attaches to the command.
- There is no verbatim, because bodies are typeset twice; code uses the `codetext` box.
- Floats are not allowed in boxes: `convert.py` rewrites figures into centred blocks and pandoc's longtables into plain tables in a `tablebox`.

## Interfaces

The template receives `exam`, `logo_path`, `question_count`, `generated`, `summary`, `sections` (entries of kind `question` or `panel`), `appendix`, `appendix_title`, `has_toc`, `solutions` and `explanations`. `app/render.py` and `app/model.py` define these fields; a rename must be made in all three places.

## Tests

`exporter/tests/test_render.py` and `test_export.py` render and compile real documents (placement, page splitting, case studies, scenarios). Run `docker compose exec exporter pytest -q`.
