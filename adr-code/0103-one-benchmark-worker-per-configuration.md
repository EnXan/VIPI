# ADR 0103: One benchmark worker per configuration

Status: Accepted, 2026-11-28. Amends the worker recycling in
[ADR 0046](0046-product-ocr-benchmark.md).

## Context and sources

ADR 0046 recycled local benchmark workers after four images to reproduce the
MPS workaround of ADR 0044, which avoided cumulative MPS memory exhaustion on a
16 GB Apple M2. `research.evaluate` runs use the same runner.

Models load lazily, so the first image of every worker includes the cold load in
its OCR or detection time. On the 16 GB M2 the first d1 check of a fresh process
took 56.5 s and, with the weights in the page cache, 24.6 s; warm text checks
took about 1 s. ADR 0086 reports 5–6 s for Clef-Flash weight loading alone on an
M4 Pro. With four-image workers a quarter of all images carries a load, a
450-image local evaluation loads the models about 113 times, and p95 latency
mixes cold and warm scans. The latency targets in #144 are warm.

The cause of the original growth was fixed in ADR 0080: over 30 direct d1
decisions on the M2, MPS driver memory settled at 6.8–7.5 GiB instead of reaching
11.65 GiB after 15. In this session one M2 process completed 16 balanced scans
with d1 on MPS without a failure. The system had about 14 GB of swap in use
from other applications.

## Decision

`run_configuration` starts one worker with all remaining images of a
configuration. When a worker exits early, its image in progress is recorded as
failed and a new worker continues with the unrecorded images, as before. The
manifest protocol states this, so a run directory started under the four-image
protocol cannot be resumed with this code and needs a new directory.

## Alternatives

- Keep four-image workers: reproduces the old protocol, but repeats the model
  load about 113 times per 450 images and contaminates latency percentiles.
- A configurable recycle interval: no measured value supports any interval, and
  ADR 0080 removed the measured cause.
- Recycle on a memory threshold: needs a threshold without evidence and
  platform-specific memory probes.

## Consequences

Each configuration loads its models once. Apart from the first image, image
times are warm scans. If MPS memory still grows on a machine, the worker ends
with an error, that image is recorded as failed and the remaining images run in
a new worker; the failure stays visible in the denominators. Results are not
directly comparable with four-image runs in total time or cold-load share.

## Validation boundary

Unit tests check that a local run passes all images to one worker and that a
new worker continues after an early exit. A full 450-image single-worker run has
not been measured yet; driver memory over a complete evaluation on the M4 Pro
(48 GB) and on the 16 GB M2 is unverified. Windows and Linux are unverified.
