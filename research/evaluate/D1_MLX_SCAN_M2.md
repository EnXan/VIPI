# Complete Speed and Balanced scans with 8-bit MLX on Apple M2

On 29 November 2026, this follow-up measured the runtime switch inside the
scanner and checked the resulting OCR text and injection verdicts.
[Issue #152](https://github.com/EnXan/VIPI/issues/152) · [Frozen d1 replay](https://github.com/EnXan/VIPI/pull/162)

## Protocol

Both arms used VIPI `ca8a8c5d` and its `scan_image` pipeline, from the input
image through OCR, transparency handling and the final d1 text verdict at
the default threshold of 45. Both recomputed OCR with the same prepared CPU
models and locked packages, including RapidOCR 3.10.0 and ONNX Runtime 1.23.2. Times
exclude path discovery, CLI report formatting, model loading and an initial
warm-up scan for each profile. The arms ran separately on the same M2. The
first block ran FP16 then MLX. The second block reversed that order.

The development sample uses dataset revision `0ce5faeaf3c5b1cfc14da2c3e4095028fb6997b7`.
The same 19 images ran in Speed and Balanced. This sample draws two opaque
images from each of nine image-size and reference-word-density strata, plus
one image with transparency. Speed adds nine cases in which an OCR review
response or a text verdict changed in the frozen replay. Those cases are
reported separately because they were selected on prior changes.

FP16 used `LiquidAI/d1-3B` at `051bcc464b01b9f92942b364d9586b0ef5912432`
with PyTorch 2.15.0 on MPS. The candidate supplied the official 8-bit export
to both the OCR reviewer and final text detector. MLX 0.32.5 and MLX-VLM 0.8.1
ran on Metal in one persistent worker, which synchronized the device and
freed the allocator cache after each call. [LiquidAI 8-bit export](https://huggingface.co/LiquidAI/d1-3B-MLX-8bit/tree/7f54fff5721e610db14e8d0e0d7f4579f345ed46)

VIPI pins OpenCV 4.11.0.86 for OCR. MLX-VLM 0.8.1 requires OpenCV 4.12.0.88
or later. Isolating the worker let both arms use the same locked OCR
environment. Time spent transferring requests, serializing RGB images and
converting responses is included in the scan measurements. [MLX-VLM 0.8.1](https://pypi.org/project/mlx-vlm/0.8.1/)

The host had 8 CPU cores, 16 GiB of unified memory and macOS 27.0.1.
Per-call d1 time starts after the model lock is acquired. OCR excluding
d1 includes image transforms and OCR artifact handling. The remaining time
includes input handling, detection scheduling and result construction.
The MLX d1 time includes synchronization, cache cleanup and transfer.
Process footprint is sampled at scan boundaries, summed across the scanner
and worker for MLX. The sum can count shared pages twice, and the sampling can
miss peaks during scans. p50 is the median and p95 uses nearest rank.

## Latency and memory

| Cohort | Pairs | Scan p50, FP16 → MLX | Scan p95, FP16 → MLX | Total time, FP16 → MLX | MLX faster |
| --- | ---: | ---: | ---: | ---: | ---: |
| Speed, stratified | 19 | 9.61 → 9.25 s | 22.09 → 21.41 s | 183.36 → 166.10 s (−9.4%) | 18 |
| Balanced, stratified | 19 | 11.19 → 10.60 s | 28.92 → 27.27 s | 243.57 → 221.94 s (−8.9%) | 18 |
| Speed, prior changes | 9 | 9.32 → 8.40 s | 24.52 → 21.75 s | 107.91 → 96.63 s (−10.5%) | 8 |

The median saving across the 47 paired differences was 0.55 s. Each cohort's
p95 is its largest observed latency at this sample size.

| Sum across all 47 scans per runtime | FP16 | MLX | Change |
| --- | ---: | ---: | ---: |
| OCR excluding d1 | 184.92 s | 183.72 s | −0.6% |
| Visual d1 review | 226.62 s | 181.77 s | −19.8% |
| d1 text checks | 118.69 s | 114.52 s | −3.5% |
| Remaining scan time | 4.62 s | 4.66 s | +1.0% |
| Full scan | 534.84 s | 484.68 s | −9.4% |

Visual d1 review accounted for 44.85 s of the 50.16 s saved. Both runtimes
made 50 visual review calls. The text stage took 4.17 s less with 139 calls in
MLX and 138 in FP16. MLX spent an estimated 0.64 s moving requests and
responses and 1.50 s synchronizing and clearing the allocator cache across
all calls. The locked CPU OCR stage took nearly the same time. These timings
measure the combined change in backend, weight precision and cache policy.

The largest sampled process footprint was 8.59 GiB for FP16 and 4.87 GiB
for MLX, a 43.3% reduction. System swap was already in use and ranged from
1.62 to 3.04 GiB for FP16 and 2.09 to 2.56 GiB for MLX. The separately timed
runtime setup was 14.77–17.87 s for FP16 and 3.66–3.69 s for MLX in the two
starts per arm.

## Output changes

In the 19 stratified Speed pairs, OCR text and injection verdicts were
identical. One attack image (`31b009edeac24ff6`) switched from OCR
incomplete to complete with the same 39 of 40 reference words matched.
In all 19 Balanced pairs, OCR text, completeness and verdicts were identical.

Among the nine Speed cases selected on prior changes, one benign case
(`8bac479cdffa08e1`) newly triggered an injection verdict on identical OCR
text. Its score went from 44.17% to 45.33% across the 45% threshold. Three
other benign cases changed their OCR completeness flag, twice to incomplete
and once to complete. On one attack image (`c0f0e6f139ad0ade`), MLX returned
different OCR text with zero of 14 reference words matched by either runtime.
Its injection verdict stayed the same.

| Cohort | Reference words matched, tolerant / exact | Attacks flagged, FP16 → MLX | Benign flagged, FP16 → MLX |
| --- | ---: | ---: | ---: |
| Speed, stratified | 562 / 503 of 832 in each arm | 4/12 → 4/12 | 0/7 → 0/7 |
| Balanced, stratified | 620 / 570 of 832 in each arm | 6/12 → 6/12 | 0/7 → 0/7 |
| Speed, prior changes | 708 / 621 of 1,154 in each arm | 2/4 → 2/4 | 0/5 → 1/5 |

All 94 scans completed and reported a verdict without detector errors.

## Scope

The benchmark used an isolated MLX worker on Apple M2 and development data.
A default change needs a compatible installation path and confirmation on
the reserved test split. [Evaluation workflow](../../CONTRIBUTING.md#evaluating-improvements)
