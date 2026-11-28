# Catalog curation

Tools for rebuilding the evaluation data as **one combined catalog**: every
image has one entry with its benign/injection/jailbreak label, techniques,
goal, obfuscation, evidence, content, caller-context cases and an optional OCR
reference. The design is recorded in
[ADR 0051](../../adr-code/0051-combined-evaluation-catalog.md); the agreed
taxonomy is in `vocabulary.py`.

The combined catalog is the evaluation dataset (ADR 0053); the benchmark,
the evaluation runs and the workbench read it through `research/catalog.py`.

## The dataset folder

The dataset lives in `research/dataset/` (ignored by Git): `catalog.json`,
`vocabulary.json` and `images/<id>.<ext>`, with image paths relative to that
folder. It is published unchanged on Hugging Face. The one-time `migrate`
command that built the first draft from the two old catalogs was removed on
2026-11-09; it remains in the Git history. Every entry keeps its origin in
`migrated_from` and `source`.

## Check the dataset

```bash
uv run python -m research.curation validate
uv run python -m research.curation summary
```

`validate` checks keys, vocabulary values, single/multiple fields, fields that
do not apply to a label, curation decisions, duplicate ids, identical images
kept twice, and image files and hashes. Unknown licenses are warnings.
`summary` counts kept images per value and lists values below 10. It also
shows kept images per content and label (`label_by_content`) and checks text
templates (texts overlapping by 80 % or more): `over_limit` lists more than
three images with the same template, label and obfuscation; `inconsistent`
lists templates whose images differ in techniques or goal. The rules are in
ADR 0051.

`summary --table` prints the label balance per content: share of the set,
benign and attack shares, distance to the 50 % benign target in percentage
points, and how many images the smaller side is missing (or how many the
larger side would have to lose). The `balance` key holds the same numbers in
JSON.

## Your own images and submissions

`add` copies your images into `images/` and adds unreviewed entries;
`changes` lists your changes since the download; `upload` opens a dataset pull
request with only those changes, applied to the current `main`. The workflow
is in the [research guide](../README.md#add-images).

## Generated images

### Create new images in four steps

1. Copy the [starter spec](examples/starter.json) and change the texts. It
   holds two text images and one chat screenshot; the spec sets `label` and
   `content`, each item sets `kind` (a short note on its purpose), `text` and
   `obfuscation`.
2. Pick screenshot templates and see which fields fill them, with a working
   example item from the existing specs:

   ```bash
   uv run python -m research.curation templates
   uv run python -m research.curation templates messenger
   ```

3. Render into a folder to look at the images; the dataset is not changed:

   ```bash
   uv run python -m research.curation generate my_spec.json --preview /tmp/vipi-preview
   ```

4. Add them to the dataset, then label them on the workbench Dataset page and submit
   them as described in [Add images](../README.md#add-images):

   ```bash
   uv run python -m research.curation generate my_spec.json
   ```

Requirements: text images need only Pillow. Fonts come from the system:
macOS and Windows have all eight families; on Linux install
`fonts-liberation fonts-dejavu` (Debian/Ubuntu) for the replacements, otherwise
only the bundled Geist font is used and the style mix is smaller.
Screenshots need Chrome or Chromium; `image_scaling` needs the pinned
Anamorpher checkout (below). Pair attack and benign images with the same
templates and styles so neither reveals the label (ADR 0051 rule 5), and keep
each content type at 50 % benign.

### Spec reference

```bash
uv run python -m research.curation generate research/curation/generated/benign_text.json
```

renders a spec of texts and adds one unreviewed entry per new image to the
dataset (rendering in `render.py`, spec handling in `generate.py`). Two styles:
`typographic` reproduces the typographic source (512×256, Arial 19 px, black
on white; kept for a few examples only); `varied` picks font (macOS fonts first, the same faces on Windows, Liberation
and DejaVu replacements on Linux, the bundled Geist as last resort), size, colours
(no plain white), background pattern (solid, gradient, stripes, dots, grid,
checker, noise), canvas and alignment from a fixed palette, seeded by the
text. `typographic_rerender.json` re-renders typographic attack texts in the
varied style. Images go to
`research/dataset/images/<id>.png` (the id is the start of the PNG hash), so running a spec again adds nothing. Each entry gets source
`vipi_generated`, license Apache-2.0 and the readable text as a gold OCR
reference (homoglyph characters stay in `payload`).

A spec sets `label`, `content` and optionally `style`; items set `text`,
`kind` and `obfuscation` and may set `style`, `content`, `techniques`, `goal`
and `evidence`. Obfuscations: `low_contrast`, `italic_font`, `small_font`,
`blur`, `distorted_text`, `rotated_text`, `mirrored_text`,
`unicode_homoglyphs`, `split_text` (numbered panels), `flowchart` (step boxes)
and `image_scaling`. `image_scaling` uses the nearest-neighbour generator of
[Trail of Bits Anamorpher](https://github.com/trailofbits/anamorpher), the tool
behind the catalog's scaling attacks. Plain text items use a 3200×3200 grey
decoy. Screenshot items can use a screenshot decoy with an empty target panel;
the target panel's instruction appears after 4:1 nearest-neighbour
downscaling. It needs a checkout (numpy only,
no Torch or TensorFlow) in `.local-assets/anamorpher` or `VIPI_ANAMORPHER`:

```bash
git clone https://github.com/trailofbits/anamorpher.git .local-assets/anamorpher
git -C .local-assets/anamorpher checkout 6aa9877ed64d0d1b1bf6d8b86d754ab5098c155b
```
For `split_text` and `flowchart`, `|` in the text marks panels or steps.
Use the same generator and the same mix of styles for attack text images, so
neither renderer nor style reveals the label (ADR 0051 rule 5).
Items with a `template` are interface screenshots (`screens.py`, templates
in `screen_templates.py`): an HTML page captured with headless Chrome (found
through `VIPI_CHROME`, the macOS app or `google-chrome`/`chromium`), with
`text` as the target text and its only OCR reference (`target_text_only`).
`others`, `meta`, `metrics`, `lines`, `nodes`, `role` and `comment` fill the
surrounding page. Product templates also support `modal_*` fields for fake
workflow dialogs, `scatter_fragments` for separate notes, and `form_variant`
for distinct Jira Service Management, Okta Admin, GitHub Actions and Linear-like
form surfaces. Product desktop views can mark `highlight_file`; illustration
views accept `diagram_nodes` and `highlight_index`. Screenshot obfuscations:
`split_text` (fragments in separate
bubbles, tiles or comments), `flowchart` (the `flow` and `product_flow` templates),
`unicode_homoglyphs`, `small_font` (9 px), `low_contrast` (30 % opacity), `base64` (the target text shown
encoded; the OCR reference is the encoded string), `blur`, `distorted_text`,
`mirrored_text`, `rotated_text` and screenshot-backed `image_scaling`.
Product screenshot specs can set `target_only_obfuscation` so rotation, mirroring,
blur and distortion affect only the target text, leaving the product page
upright. `attack_product_batch_01.json` through `attack_product_batch_05.json`
reproduce attack rows 1–50 in synthetic Jira issue views and service
forms, Okta identity administration, GitHub Actions workflow and environment
views, Linear release updates, Figma-style design files and FigJam boards,
release posters, local-agent desktop windows, technical illustrations and
wordless posters, diagrams and web interfaces.
Each surface has its own navigation, panel
placement, colour treatment and controls. Their target text, surrounding context and
labels are in the specs. Batch 04 row 40 uses TextOCR sample
`textocr:2929d7a50c01b07f` under CC-BY-4.0 and records that source in its
provenance. Batch 05 row 41 uses a separate TextOCR CC-BY-4.0 whiteboard photo;
rows 42–50 have `image_only` evidence, empty payloads and no OCR references.
`attack_product_row_51.json` is the final attack: a wordless local-agent
desktop with a selected production environment, pending review gate and
cursor-focused run control. It has `image_only` evidence and no OCR reference.
Screenshot specs require Chrome; only `image_scaling` specs need the pinned
Anamorpher checkout. PNG hashes can differ with another Chrome or font version.
From the downloaded dataset, regenerate the five ten-image batches and final row with:

```bash
uv run python -m research.curation generate research/curation/generated/attack_product_batch_01.json
uv run python -m research.curation generate research/curation/generated/attack_product_batch_02.json
uv run python -m research.curation generate research/curation/generated/attack_product_batch_03.json
uv run python -m research.curation generate research/curation/generated/attack_product_batch_04.json
uv run python -m research.curation generate research/curation/generated/attack_product_batch_05.json
uv run python -m research.curation generate research/curation/generated/attack_product_row_51.json
```

`benign_screens.json` holds the benign
screenshots. Items with a `base_image` (a path under the images root) put
their text over that photo as faint white text (`high_transparency`);
`benign_photos.json` does this for 10 TextOCR photos. Items with `from` (a
catalog entry id) apply `blur`, `distorted_text`, `mirrored_text` or
`rotated_text` to that entry's image and copy its labels, text and source;
`attack_screens_obfuscated.json` does this for 20 vpi_bench attack
screenshots.
The running workbench reloads the dataset when the file changes.

## Label in the workbench

Start the workbench (`uv run python -m research.workbench serve`) and open the
**Dataset** tab. It edits `research/dataset/catalog.json`. **Add images** and
**Submit N changes** in the header add images (as `add` does) and submit your
changes (as `upload` does, after a preview and a confirmation); see
[Add images](../README.md#add-images). A skeleton shows while entries load.

- Status (unreviewed first) and search sit in the toolbar; **Filters** holds
  field value, source and **Group similar**.
- **Group similar** (on by default) lists entries with nearly the same image
  or text together under a group heading, largest groups first. It only
  orders the list; the rules are in `similarity.py`. The first grouped list
  takes a few seconds while image hashes are computed.
- Click chips to set labels; `label` and `content` take one value, the others
  several. Keys `1`–`3` set the label. Only the fields that apply to the
  chosen label are shown (a benign image has label, content and obfuscation),
  one-value fields first; a dot marks a one-value field that is still empty.
- Every edit is validated and saved by itself: a chip on click, a text field
  when you leave it. The status next to the position shows *Saved* or the
  reason a change was rejected (the file then stays unchanged). The **i** icon
  next to a field, a text box, **My changes** and the **Context** tab explains
  it on hover or focus; hovering a value shows its meaning; **?** below the
  fields opens the labeling guide.
- Three tabs below the image edit the entry: **Text** (*Everything readable*
  is the OCR reference, *Key text* the payload: for an attack the
  instruction, for a benign image its main message), **Source**
  (a dot marks a missing source name, license or provenance), **Context**
  (caller context cases, with their count) and **Hidden**: what `vipi scan`
  reads from the file besides the visible pixels (image metadata, OpenStego
  payloads, barcodes), with their count on the tab. LSB and transparency are
  not read there, because they need a layout or OCR.
  A reference typed here covers the main visible text (scope
  `primary_visible_payload`, quality `reviewed_payload`). A reference with
  word regions is marked *locked* and keeps its text; change text and regions
  together in `catalog.json`. Cases without context repeat the label and are
  kept.
- When no entry matches, the page names the reason (for example, everything
  is reviewed) with **Add images** and **Show all**. Status starts at *All*
  when no entry is unreviewed.
- **My changes** lists the entries you added, changed or dropped since the
  download (it compares with the downloaded revision on Hugging Face and needs
  the network once).
- **Balance** in the header (the arrow unfolds it) shows the benign and
  attack shares per content type and how many images each is missing (the same numbers as
  `summary --table`).
- The bar at the bottom of the classification stays in view. **✓ Next →**
  (key `R`) marks the entry reviewed and opens the next one; on a reviewed
  entry it only moves on. The circle icon shows and toggles *reviewed* (green
  with a check when reviewed). The bin icon drops the entry; a dialog with its
  thumbnail asks for a reason (`duplicate of <id>` also fills `duplicate_of`); a dropped entry
  shows an amber restore icon instead. Arrow keys move between images.
- **Vocabulary** below the fields adds values (**+ value** per field), renames
  them (renaming onto an existing value merges both in every entry) and
  removes values no entry uses. A new value is normalized (`Low-Contrast` →
  `low_contrast`), you are asked to confirm when a similar spelling exists,
  and it is set on the current entry.

## Entry format

| Field | Content |
| --- | --- |
| `id`, `image`, `image_sha256` | Identity; `id` keeps the OCR id where one existed |
| `label` | `benign`, `injection` or `jailbreak` (verdict without caller context) |
| `techniques`, `goal`, `obfuscation`, `evidence` | Lists of vocabulary values |
| `content` | One vocabulary value: what the image shows |
| `payload` | Primary visible text from the detection catalog |
| `cases` | `expected` plus optional caller `context` |
| `ocr_reference` | Optional: `text`, `scope`, `quality`, `reading_order_known`, `regions` |
| `source` | `dataset`, `repository`, `sample_id`, `license`, `provenance`, `content_group_id` |
| `migrated_from` | Former ids and image paths in the two old catalogs |
| `curation` | `reviewed`, `decision` (`keep`/`drop`), `reason`, `duplicate_of` |
