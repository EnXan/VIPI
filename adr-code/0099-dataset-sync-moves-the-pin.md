# ADR 0099: Sync replays your dataset changes onto main and moves the pin

Status: Accepted, 2026-11-28.

## Context and sources

The Dataset page's **Submit changes** reported all 46 local changes of the
user as conflicts ("changed on Hugging Face since your download") and asked
to download the new revision and redo them. A comparison of the local
catalog, the pinned revision `91eeb7d6` (`research/dataset.json`) and the
current `main` `0ce5faea` showed that every one of the 46 entries was already
identical on `main`: the user's earlier pull request had been merged. The
conflict rule of [ADR 0056](0056-contribute-only-changes.md) counted any
entry changed on `main` since the download as a conflict, even when `main`
held exactly the local version. The user asked for a button that syncs
automatically instead of the manual download.

Asked on 2026-11-28 whether a sync should move `research/dataset.json` (the
revision evaluations are pinned to) or keep a separate local pin, the user
chose to move the pin.

## Decision

- **Conflict rule (revises ADR 0056).** An entry you changed or dropped is a
  conflict only when `main` differs from both the downloaded version and
  yours. When `main` already holds your version, it is no conflict, and a
  submission whose result equals `main` is reported as *nothing new*
  (`nothing_new`); `upload` then refuses to open an empty pull request.
- **`contribute.sync`** moves the download to the current `main`:
  - per entry and field, a three-way merge of yours, the pinned revision and
    `main`: what only you changed stays, what only `main` changed is taken,
    equal changes merge, and an entry dropped locally and removed on `main` is
    the same decision;
  - a field both sides changed differently, or an entry removed on one side
    and edited on the other, is a conflict; then nothing is written;
  - the vocabulary merges as in submissions;
  - images the result references but the folder lacks are downloaded at
    `main`; images only removed entries used are deleted;
  - `catalog.json`, `vocabulary.json` and the pin in `research/dataset.json`
    are written last.
- **Workbench.** The submit dialog shows **Sync with main** when there are
  conflicts or nothing new (`POST /api/curation/sync`, with confirmation).
  After a sync the server forgets the cached old revision, so *My changes*
  and the change count compare with the new pin. The header's change count
  comes from `GET /api/curation/changes`.

## Alternatives

- **Separate local pin** (an ignored file beside `research/dataset.json`).
  Keeps the tracked pin until someone moves it on purpose, but leaves two
  revisions that can disagree about what "your changes" are.
- **Take `main` for conflicting fields.** Never blocks, but silently drops
  local edits.
- **Keep the manual path** (`research.download` at the new revision, then
  redo the work). Loses local edits that were not merged.

## Consequences

- A sync changes the tracked `research/dataset.json`. Committing it is the
  pull request that moves VIPI to the new dataset revision; saved baselines
  then report a changed dataset until they are re-run.
- Sync needs the network (Hugging Face, read-only, no token).
- Real conflicts still need a manual decision; the dialog lists them.

## Validation boundary

Unit tests cover the conflict rule, the field-wise merge, a sync with new
images and a sync that stops on a conflict (Hugging Face mocked), and the
route. A sync against the real `EnXan/VIPI-evaluation` ran on a scratch copy
of the dataset with its own pin file: the copy then equalled `main`
(554 entries) and validated without errors. The real `research/dataset.json`
was not changed. Conflicting syncs against the real repository were not run.
