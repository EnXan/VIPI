# ADR 0098: The workbench has a light and a dark theme with one accent

Status: Accepted, 2026-11-28.

## Context and sources

The workbench used the brand colors directly: Ink `#0B0C10` as the page,
Paper `#F2F3F5` as text and as the only emphasis, and Graphite `#1A1C22` for
borders. User feedback on the reworked Evaluate page: the cards were hard to
tell apart, the pure black felt harsh, and nothing but white marked an action.
Graphite on Ink differs by about 1.2:1, so card edges almost vanished, and the
primary button, the active tab and body text all shared Paper.

The CLI already uses one color besides black and white: ANSI cyan for the logo,
headings and spinners (`src/vipi/cli.py`). Red, amber and green carry scan
results (injection, review, clean) and cannot double as an accent.

Several directions were shown as mock-ups: depth only, blue, violet, CLI cyan,
and three softer variants (slate, warm graphite, light paper). The user chose
warm graphite as the dark theme and light paper as the light theme.

## Decision

- The workbench defines semantic tokens (`--bg`, `--surface`, `--raised`,
  `--line`, `--text`, `--muted`, `--accent`, the status colors with `-text`
  and `-tint` variants, and a few more) in `research/workbench/static/style.css`
  and uses only these; it no longer reads the brand grays directly.
- Light "paper": `#F4F4F1` page, white cards, `#22231F` text, accent
  `#2F7F82`. Dark "graphite": `#1E1E1C` page, `#272725` cards, `#E8E6E1` text,
  accent `#7DB3AC`. Cards have their own surface, not only a border.
- The accent is a muted petrol related to the CLI's cyan. It marks only what
  can be clicked or selected: primary buttons, the active tab, focus, selected
  chips, progress. It never marks a result.
- Status colors are muted per theme; their meaning is unchanged.
- The page follows the system setting. A topbar button cycles system, light
  and dark and stores a choice in `localStorage` (`vipi-theme`); an inline
  script applies it before the first paint.
- The logo stays Ink or Paper: the dark theme shows the white logo, the light
  theme the black one.
- The palettes are recorded in `assets/tokens/vipi-tokens.{css,json}` as
  `--vipi-light-*` and `--vipi-dark-*`, and on the brand page under
  "Interface themes".

## Alternatives

- **Keep Ink and Paper, add depth only.** Fixes the card edges but keeps the
  hard contrast the user disliked and gives actions no distinct color.
- **Blue or violet accent.** No link to existing VIPI material.
- **Pure CLI cyan (`#00FFFF` / `#2DD4DF`).** Too bright as a fill; the user
  found it harsh.
- **One theme only.** Light suits long labeling sessions, dark matches the
  CLI and the brand; both were wanted.

## Consequences

- The workbench CSS uses semantic names, so a later palette change touches the
  two theme blocks only.
- Canvas drawing in the Editor (selection dashes, text-line outlines) keeps its
  fixed black and white dashes, because they sit on the image, not on the page.
- The README's Editor screenshot (`assets/demo/vipi-editor.png`) still shows
  the old colors until it is retaken.

## Validation boundary

Checked in Chrome at 1440 × 900 in both themes on Scan, Evaluate (list and
run), Dataset and Editor, and the toggle cycle with its stored value. Safari,
Firefox and contrast measurements per token pair were not checked.
