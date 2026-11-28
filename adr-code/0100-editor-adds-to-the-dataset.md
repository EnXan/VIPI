# ADR 0100: The Editor adds its image to the dataset directly

Status: Accepted, 2026-11-28.

## Context and sources

The Editor ([ADR 0093](0093-fixture-editor.md)) builds test images with known
content, but getting one into the evaluation dataset meant exporting it,
then uploading the file again on the Dataset page and typing label, text and
source by hand. The user: the Editor exists for that, so it should move the
image into the dataset without a download. Asked on 2026-11-28, the user chose
a short dialog with prefilled, editable source fields over a one-click add
with fixed values.

## Decision

- **Add to dataset** in the Editor's file bar takes the written image (the
  same bytes *Export* saves, hidden channels included) and sends it to the
  existing `POST /api/curation/images`, so it gets the same id, duplicate
  check and validation as **Add images**.
- From the editor: the ground-truth label, the obfuscation values the
  dataset vocabulary knows (others are left out), and the visible text
  (`expected.ocr` of the fixture) as OCR reference
  (`primary_visible_payload`, `reviewed_payload`). They are written with the
  existing entry update right after the add.
- The dialog asks for the content type (required) and shows source name
  `vipi_editor`, provenance *Made with the VIPI workbench editor* and the
  license used last (kept in the browser, `vipi-editor-license`), all
  editable.
- Only PNG, JPEG and WebP go in, as on the Dataset page; SVG output is refused
  with a message. An image already in the dataset is reported with its id.
- The entry is unreviewed; the Dataset page refreshes and lists it under
  *My changes*.
- Because such images can carry hidden channels, the Dataset page has a
  **Hidden** tab (`GET /api/curation/entries/<id>/hidden`): image metadata,
  OpenStego payloads and barcodes as `vipi scan` reads them, with their count
  on the tab. LSB needs a layout and transparency needs OCR, so neither is
  read there.

## Alternatives

- **Fixed values, no dialog.** Faster, but content type and license would not
  be asked per image.
- **A second export menu item.** Hides a main step of the Editor behind a
  menu.
- **A new server endpoint for editor entries.** Unneeded: the two existing
  calls cover it.

## Consequences

- Payload (*Key text*) and the remaining classification fields stay empty
  until the entry is labeled on the Dataset page.
- Changing only obfuscation chips does not change the image, so the same
  image is reported as already in the dataset.

## Validation boundary

Checked in Chrome on a scratch copy of the dataset: two images added (one
with `small_font`), label, content, obfuscation, OCR reference and source as
expected, a repeat reported as already present, both listed under *My
changes*; dialog in both themes. No unit test covers the browser flow; the
server calls it uses are covered by existing tests. SVG refusal was not
clicked through.
