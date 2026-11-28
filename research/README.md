# Research

Research tools import `vipi`; product code must not import research or Flask.
The research workspace has these areas:

| Directory | Purpose |
| --- | --- |
| [`dataset/`](#download-images) | The evaluation dataset (downloaded, ignored by Git), read through `catalog.py` |
| [`curation/`](curation/README.md) | Dataset validation, vocabulary, labeling store and image generators |
| [`evaluate/`](evaluate/README.md) | Frozen development/test split, evaluation runs of scan configurations and the saved baseline |
| [`ocr_eval/`](ocr_eval/README.md) | OCR metrics, the dataset benchmark, retained experiments and historical reports |
| [`workbench/`](workbench/README.md) | Local interface: scan an image, evaluate against the baseline, add, label and submit dataset images |

Start the workbench from the repository root:

```bash
uv run python -m research.workbench serve
```

Images and labels are maintained together in the public
[VIPI Evaluation dataset](https://huggingface.co/datasets/EnXan/VIPI-evaluation).
GitHub tracks the evaluation code and the exact dataset commit in `dataset.json`.

## Download images

Run these commands from a VIPI source checkout. For downloading only, install
the research dependencies below. For workbench scans, use the full
[development setup](../docs/development.md) with the OCR and detector extras.

```bash
uv sync --extra research
uv run python -m research.download
```

Public downloads require no Hugging Face account or token. The command uses
the full commit SHA in [`dataset.json`](dataset.json) and places the dataset
in `research/dataset/`: `catalog.json`, `vocabulary.json` and `images/`
(ADR 0053). These copies are ignored by Git. Existing downloaded files can be reused and
remain available offline. Downloading again overwrites local catalog edits;
submit them first (see [Add images](#add-images)).

## Add images

![Download the pinned dataset, add and label images on the workbench Dataset page or with research.curation, submit your changes as a Hugging Face pull request; after the maintainer merges it, a GitHub pull request moves VIPI to the new dataset revision.](../assets/diagrams/vipi-dataset.svg)

Submit each image and its catalog changes together as a pull request on the
[dataset repository](https://huggingface.co/datasets/EnXan/VIPI-evaluation).
You need a Hugging Face account to submit a contribution. Through its website,
upload the image and updated catalog using **Open as a pull request**. The
[dataset contribution guide](https://huggingface.co/datasets/EnXan/VIPI-evaluation/blob/main/CONTRIBUTING.md)
also describes that workflow.

From this source checkout, after downloading the dataset:

Everything below works on the workbench **Dataset** page
(`uv run python -m research.workbench serve`): **Add images**, label, then
**Submit N changes**. The commands do the same from a terminal.

1. **Add your images.** On the Dataset page, press **Add images**, choose or
   drop the files and fill in label, content type, source name, license and
   provenance. From a terminal:

   ```bash
   uv run python -m research.curation add shots/*.png --label benign --content web_page --source my_screenshots --license CC-BY-4.0 --provenance "Screenshots of my demo shop"
   ```

   Each image gets an unreviewed entry; identical images already in the
   dataset are skipped. To render new images instead, use the
   [image generators](curation/README.md#generated-images), or build one in
   the workbench **Editor** and press **Add to dataset** there.

2. **Label them** on the Dataset page: after adding, **My changes** is
   ticked and the new entries are listed. Set the classification following
   the [labeling guide](curation/LABELING_GUIDE.md), type everything readable
   in the image (the OCR reference) and the key text (the payload: what
   decides the label), check source and license, and press **✓ Next →** (key `R`) for
   each entry. **Balance** shows where benign or attack images are missing; keep
   each content type at 50 % benign.

3. **Check and submit.** Sign in to Hugging Face once in a terminal
   (`uv run hf auth login`; the page never asks for the token). On the Dataset
   page, **Submit N changes** shows how many entries you added, changed and
   dropped and any conflict, and opens the pull request after you confirm.
   From a terminal:

   ```bash
   uv run python -m research.curation validate
   uv run python -m research.curation changes
   uv run hf auth login
   uv run python -m research.curation upload --dry-run
   uv run python -m research.curation upload --message "Add demo shop screenshots"
   ```

   `upload` sends only your changes: entries you added, changed or dropped
   since your download, applied to the current `main` of the dataset, plus
   your new images. Others' contributions merged meanwhile stay intact. An
   entry that `main` already holds in your version (for example after your
   pull request was merged) is no conflict. When `main` moved on, **Sync with
   main** in the submit dialog takes it, keeps your changes field by field,
   fetches new images and moves `research/dataset.json` to it; commit that
   file to move VIPI to the new revision. If someone changed the same field of
   the same entry, it stops and names the conflict.

Only the owner or authorized maintainers merge submissions. Images in a public
PR can be visible before review; do not submit confidential material or real
credentials. The official dataset contains accepted contributions from `main`.

## Review and adopt dataset changes

The maintainer reviews the image, catalog diff, transcript, classification,
caller context and source information in the
[dataset PR list](https://huggingface.co/datasets/EnXan/VIPI-evaluation/discussions).
Merging the PR approves its inclusion in the dataset.

To use the updated dataset in VIPI, update `revision` in `research/dataset.json`
to the full reviewed dataset commit SHA through a GitHub PR, then rerun
`uv run python -m research.download`. A merge on Hugging Face does not
automatically change this project's pinned evaluation inputs.

New or changed entries change the split and make saved baselines stale.
In the same PR, regenerate and review the split, then save fresh baselines:

```bash
uv run python -m research.evaluate split
uv run python -m research.evaluate split --check
```

See the [evaluation guide](evaluate/README.md#splits) before committing a
regenerated split.
