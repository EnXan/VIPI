# Contributing

Thanks for helping improve VIPI. Contributions are welcome through GitHub pull
requests.

## Evaluation dataset

Evaluation images and labels are contributed through pull requests on the
[Hugging Face dataset](https://huggingface.co/datasets/EnXan/VIPI-evaluation),
where maintainers review them together before merging. Follow the
[local image contribution instructions](research/README.md#add-images) for
browser and CLI submissions, catalog paths and the approval process.
The GitHub repository contains evaluation code and a pinned dataset revision;
see [download images](research/README.md#download-images) to retrieve matching
local data with `uv run python -m research.download`.

## Before you start

For a substantial change, open an issue first to discuss the approach. For a
small bug fix or documentation improvement, you can open a pull request
directly. Please keep changes focused and avoid including unrelated cleanup.

## Development setup

VIPI development uses Python 3.12 through 3.14 and [uv](https://docs.astral.sh/uv/).
From the repository root, install the project and the dependencies used by the
development checks:

```bash
uv sync --extra ocr --extra detector-local --extra research --extra test --extra cua
```

See [Development](docs/development.md) for available commands and setup details.

## Project boundaries

- Product code belongs under `src/vipi/`.
- Research tools belong under `research/` and may import `vipi`; product code
  must not depend on research tools or Flask.
- Preserve dataset source files, reference transcripts, and provenance when
  working with research data. Read the relevant `AGENTS.md` and dataset
  catalog guide before changing datasets or dataset tooling.
- Do not commit API keys, credentials, downloaded model weights, or generated
  run artifacts.

## Evaluating improvements

A change that claims to improve OCR, injection detection or the end-to-end
scan needs a comparison with a baseline, not just a higher primary score. See
the [evaluation guide](research/evaluate/README.md) for configurations, metrics
and outputs. The workbench **Evaluate** page runs the same steps.

1. **Name the affected configuration** (for example `local-speed` or
   `cloud-google`) before editing. Include only configurations your change
   can affect.
2. **Check the baseline before changing code:**
   `uv run python -m research.evaluate status <configuration>`. `fresh` means
   the saved baseline matches the current dataset, split and configuration.
3. **Refresh a stale or missing baseline** on unmodified code:
   `uv run python -m research.evaluate run <configuration>`, then
   `uv run python -m research.evaluate save-baseline <run-id>` and commit the
   file in `research/baselines/`. A baseline produced after implementation
   started does not count.
4. **Run your change:** `uv run python -m research.evaluate run <configuration>`.
   The run compares itself with the saved baseline and writes
   `comparison.md` into its run directory. If it says "not the same inputs",
   it is not a direct comparison.
5. **Report.** Attach or link `comparison.md` in the pull request. Keep OCR
   and detection outcomes separate, and include failures, time, resources and
   cost.
6. **Review value against complexity.** Describe the modules, branches,
   dependencies and operational requirements you added, and whether the
   measured change justifies them. A small gain does not automatically justify
   a large expansion.

Use the `development` split for all of this. The `test` split is reserved for
one confirmation run before a default changes (`--confirm-test-split`); never
iterate or tune on it. Cloud runs call providers and incur charges; check a
request with `--dry-run` first.

## Pull requests

1. Create a branch for your change (or work in a fork).
2. Make the smallest focused change that addresses the issue.
3. Run the relevant checks and include their results in the pull request.
4. Open a pull request targeting `main` and complete the pull request template.
   Reference the issue with `Closes #N`, or `Refs #N` for a partial step.
5. Respond to review feedback and make sure required checks pass before merge.

The project uses automated checks and requires an approving review before a
pull request can be merged. GitHub requests review from the repository's
CODEOWNER for pull requests targeting `main`.
