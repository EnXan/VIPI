# ADR 0097: The Action posts its PR comment by default

Status: Accepted, 2026-11-28. Applies the defaults rule of
[ADR 0076](0076-action-threshold-follows-detector-default.md).

## Context and sources

`EnXan/vipi-action` has a `pr-comment` input that posts the scan summary as a
pull request comment and updates it on each run. It defaulted to `"false"`.
VIPI's own image scan (`.github/workflows/vipi-scan.yml`) never set it and only
granted `contents: read`. On EnXan/VIPI#132 the scan failed on a detection,
but no comment appeared; the run log shows `pr-comment: false` and a skipped
comment step. The finding was only visible in the failed check and the job
summary.

The comment step already treats every failure as a warning
(`scripts/comment.py`, tested in `tests/test_comment.py`): a token without
`pull-requests: write`, such as a fork PR's, prints a warning naming that
permission, and the scan's exit code is unchanged.

## Decision

- `pr-comment` defaults to `"true"`. Set `pr-comment: false` to turn it off.
- The README's workflow examples grant `pull-requests: write`.
- This ships with `v5.0.0`, which was prepared but not yet tagged. Under
  ADR 0076 the change alone would fit a minor release: the comment never
  changes findings or exit codes, and workflows without the permission get one
  warning per run.
- VIPI's own workflow grants `pull-requests: write` and sets
  `pr-comment: "true"`, because it pins `vipi-action` `v2.0.0`, where the
  default is still off.

## Alternatives

- **Keep the default off.** Rejected: a failed check without a comment is easy
  to miss, and the summary only shows after opening the job.
- **A later minor release (`v5.1.0`).** Possible under ADR 0076, but `v5` is
  not released yet, so shipping it with `v5.0.0` avoids a second release.

## Consequences

- Workflows on `@v5` with `pull-requests: write` start getting one updated
  comment per PR. Workflows without it, and fork PRs, see a warning.
- The `v5.0.0` release notes name `pr-comment: false` as the way to keep the
  previous behavior.

## Validation boundary

The Action's unit tests pass with the new default, and its `pr comment` CI job
now runs once with the default and once with the input set. VIPI's workflow
change is verified by the next scan run on EnXan/VIPI#132. Fork PRs were not
tested again; their behavior relies on the existing warning path.
