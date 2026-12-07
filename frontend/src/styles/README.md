# styles

All CSS of the app, written by hand as plain CSS (no preprocessor, no CSS-in-JS, no utility framework).

## Purpose

One dark theme (terminal look) and one light theme (modern look) share the same markup and layout. Colours, spacing and layers are CSS custom properties, so a theme is a set of token values.

## Where it fits

`index.js` is imported once, by `src/main.jsx`. Style files follow the code layers (`shared/`, `app/`, `domain/`, `features/<name>.css`), but they are global stylesheets: class names are not scoped, so a class used in a component is looked up in the folder of that component's layer. Styles contain no logic and import nothing but each other through `index.js`.

## Files

| File        | What it does                                                                              |
| ----------- | ----------------------------------------------------------------------------------------- |
| `index.js`  | Imports every stylesheet in the order the cascade needs.                                  |
| `shared/`   | Tokens and base layout, controls, tabs, dialogs, the phone overrides and the light theme. |
| `app/`      | The shell: app bar, brand, user menu, banners, theme toggle and the loading screen.       |
| `domain/`   | The question card and its renderers, and exam-level pieces (export dialog and similar).   |
| `features/` | One file per feature area.                                                                |

## How it works

### Style files

| Folder      | File                                                                                                                                               | Contents                                                                                                                                                                                                                                                                                                                  |
| ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `shared/`   | `base.css`                                                                                                                                         | `:root` tokens (the dark theme), body, headings, links, the one mouse pointer rule (links, buttons and form controls keep the arrow, so a component never sets its own `cursor`), focus ring, page container, breadcrumbs, page title.                                                                                    |
| `shared/`   | `controls.css`                                                                                                                                     | Chips, buttons, inputs, switches, segmented controls, messages, spinners, pagination, help tips, rich text.                                                                                                                                                                                                               |
| `shared/`   | `search-select.css`                                                                                                                                | The `SearchSelect` trigger, popover and its phone bottom sheet.                                                                                                                                                                                                                                                           |
| `shared/`   | `tabs.css`                                                                                                                                         | Tab strip.                                                                                                                                                                                                                                                                                                                |
| `shared/`   | `dialog.css`                                                                                                                                       | Dialogs and the crop editor.                                                                                                                                                                                                                                                                                              |
| `shared/`   | `neon.css`                                                                                                                                         | The dark theme's effects (neon terminal): page aura and grid, gradient app bar line, hero gradient text and sweep, card and tile glows, gradient buttons and switches, blue selection. Every rule starts with `:root:not([data-theme='light'])`, so light never sees them; `[data-zone='focus']` turns the loud ones off. |
| `shared/`   | `mobile.css`                                                                                                                                       | Phone overrides (`max-width: 640px`, including a taller `--app-bar-height` and the sticky exam bar) and the `pointer: coarse` tap targets (40px).                                                                                                                                                                         |
| `shared/`   | `light.css`                                                                                                                                        | The light theme: its token block and the overrides of terminal decorations and shadows.                                                                                                                                                                                                                                   |
| `shared/`   | `brand-logo.css`                                                                                                                                   | The animation of the Previsionz logo (`pzl-*`): lids draw, brain pops and twinkles, word mark rises, scan and sheen loop. `--pzl-pace` scales the intro, `.is-arrived` starts in the final state.                                                                                                                         |
| `shared/`   | `brand-logo-generic.css`                                                                                                                           | The animation of the generic CertPrepper logo (`gl-*`): check lines fade, the chevron draws, the block-letter word appears, then a slow glow and a blinking cursor. `--pzl-pace` scales the intro, `--gl-base` sets when the mark starts, `.is-arrived` starts in the final state.                                        |
| `app/`      | `shell.css`, `loader.css`                                                                                                                          | App bar, user menu, banners, theme toggle; the loading screen.                                                                                                                                                                                                                                                            |
| `domain/`   | `question.css`, `exam.css`                                                                                                                         | Question card, answer renderers, source pages and context panels; exam and export dialogs.                                                                                                                                                                                                                                |
| `features/` | `account.css`, `admin.css`, `catalog.css`, `editor.css`, `exam.css`, `imports.css`, `practice.css`, `question-form.css`, `review.css`, `voice.css` | One stylesheet per feature folder of the same name.                                                                                                                                                                                                                                                                       |

### Rules

```mermaid
flowchart LR
  subgraph tokens["Design tokens"]
    D[":root in shared/base.css (dark)"]
    L["[data-theme='light'] in shared/light.css"]
  end
  H["data-theme on html"] --> L
  D --> R["rules in every stylesheet via var(--token)"]
  L --> R
  L --> O["light-only overrides: shadows, decorations"]
```

- Cascade order (`index.js`): `shared/base`, `shared/controls`, `shared/search-select`, `shared/tabs`, `shared/dialog`, `app/shell`, `app/loader`, `domain/question`, `domain/exam`, every feature file, then `shared/neon`, `shared/mobile` and finally `shared/light`. Later files win on equal specificity, which is why the phone rules and the light theme come last. A new file must be added to `index.js` at the right place or it is not loaded.
- Fonts: Inter, IBM Plex Sans and IBM Plex Mono (Latin subset, licence OFL) come from the `@fontsource` packages that `index.js` imports, so they are served from this site and no visitor's address goes to a font provider.
- Tokens in `shared/base.css`: colours, radii, fonts, shadows, `--app-bar-height` (56px; 64px on phones), `--page-width` (1240px), `--border` and `--border-dashed`, `--pill`, `--tap` (40px touch target), `--picture-bg` (white behind question pictures), `--user-clear` (room for the fixed user button: 232px, 64px on phones), the layers `--z-sticky`, `--z-bar`, `--z-menu`, `--z-user-menu`, `--z-popover`, `--z-dialog`, `--z-toast`, `--z-loader`, the chart series colours and `--color-on-danger`. Feature stylesheets use tokens and write no raw colours. Sticky bars below the app bar use `--app-bar-height`, because the phone bar is taller.
- Dark is `:root`. Light is `:root[data-theme='light']` in `shared/light.css`, which redefines the tokens and overrides the rules that tokens cannot express, all under `[data-theme='light']`. `--font-mono` maps to Inter in light; real code uses `--font-code` in both.
- Terminal decorations (`# `, `## `, `_`, `:~$`, `cd ~/`, `)`, the card bar and the window dots) are `content: var(--deco-*)`. Light sets all `--deco-*` to `none`, so a new decoration needs only a variable, not a light rule.
- Colours: the blue comes from the Previsionz logo. `--color-primary` (`#42c9ff`) is the accent for borders, rings, glow and active text in the dark theme. `--color-primary-text` is for text and icons (the same cyan in dark, the logo's deep `#1763ef` in light, because cyan is too pale on white). `--color-primary-fill` (`#1e64fe`) fills primary buttons, the current page and badges, with white `--color-on-primary` text. `--color-warning` is amber (`#f2b84b` in dark, `#9a6700` in light).
- Look: dark is a neon terminal in the Previsionz palette (near-black `#05060a`, cyan `#43ccff` with the logo gradient to `#1e64fe`, a brighter blue `#2f7bff` / `#6fa8ff` as second accent via `--color-accent*`, lime `#b6e925` only for success) with IBM Plex Sans and Mono, `##` headings and the `:~$` brand; light is business casual in the same colours: Inter, white cards with soft blue-tinted shadows, only cyan and blue (`--color-accent*` are the logo's deeper blues in light), a soft aura behind the page (off in the focus zone), the gradient on primary buttons, the app bar line, the brand and the start heading, and no terminal cues. The Previsionz logo's pale cyan is moved towards its deep blue on white (`shared/ui/logoColors.js`). Labels are written in sentence case.
- Shared looks by selector grouping: callouts (`.message-error`, `.notice`, `.note`, `.answer-box`, `.flag-reply`, `.delete-warning`, `.upload-card-note`) take `--tone` and `--tone-soft` per selector; the sticky bottom bars (`.editor-footer`, `.import-commit-bar`, `.catalog-savebar`) share one rule in `controls.css`. `.scenario-warning` stays out of the callout group because it must come after `.exam-panel`.
- Zones: the start page, catalog, exam page, statistics and the shell are showcase zones with glow, gradients and a little motion. Learning pages (practice, a running exam, an index card session) call `useFocusZone`, which sets `data-zone="focus"` on `<html>`; `neon.css` then sets its `--fx-*` effect tokens (`--fx-bg`, `--fx-glow`, `--fx-glow-accent`, `--fx-text-glow`, `--fx-lift`) to `none`, so only state colours remain (selected in blue, right in lime, wrong in red, the focus ring in cyan). Question cards never glow. Reduced motion turns the lift, sweep and cursor blink off.
- Theme switching: `index.html` sets `data-theme` before first paint and `shared/hooks/useTheme.js` (logic in `shared/lib/theme.js`) keeps it. The choice is `dark`, `light` or auto (follows `prefers-color-scheme`).
- Responsive: the main breakpoint is `max-width: 640px`. Others in use: 700 px (the users table turns into cards), 720 px (the compare dialog stacks), 1000 px (the import review stacks its side column) and 1100 px (the editor and question form show their side rail). The shell, controls, question and import styles honour reduced motion.
- Heights use `dvh` with a `vh` line before it as fallback, so sheets stay above the mobile keyboard and the browser bars.
- Class names are global: before renaming a class used in JSX, search all style files, including `shared/mobile.css` and `shared/light.css`, which may override it. `base.css` also holds some layout (page container, breadcrumbs, page title).
- Format: short rules sit on a single line, longer ones have their declarations on a few lines. Prettier is not run over CSS. Files are edited in place so that Docker bind mounts see the change.

## Tests

There are none; layout is checked in a browser with the [uicheck](../../uicheck/README.md) scripts, for example `mobile` and `mobile_widths` for phone width.
