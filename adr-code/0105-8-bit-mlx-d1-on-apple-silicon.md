# ADR 0105: 8-bit MLX d1 on Apple Silicon

Status: Accepted for implementation, 2026-11-29. The default change requires
full development evaluation and a reserved test confirmation before merge.

## Context and sources

The frozen d1 replay measured lower memory use with LiquidAI's 8-bit MLX
export. The follow-up timed all scanner stages on a 16 GiB Apple M2. Across
47 matched scans with Speed and Balanced, the largest sampled process footprint
went from 8.59 to 4.87 GiB with MLX. Aggregate warm time fell by 9.4%, mostly
in visual OCR review. The 38 stratified scans kept the same OCR text and
injection verdicts. The nine cases drawn from previously observed changes
included one new false positive at the existing 45% threshold.
[Issue #152](https://github.com/EnXan/VIPI/issues/152) · [Frozen replay](https://github.com/EnXan/VIPI/pull/162) · [Scanner benchmark](https://github.com/EnXan/VIPI/pull/163)

MLX-VLM 0.8.1 requires OpenCV 4.12.0.88 or later. The scanner's tested OCR stack
requires OpenCV 4.11.0.86 and NumPy 1.26.4. The benchmark isolated the MLX
runtime and measured an estimated 0.64 s of transport across all 47 scans.

## Decision

Native Apple Silicon on macOS 15 or later prepares LiquidAI's pinned
`d1-3B-MLX-8bit` export when setup selects d1 for OCR review or text detection.
Setup also installs the pinned Python dependencies into a dedicated cache
environment. Scans reuse one offline MLX worker for both roles and preserve
the tested image preview sizes and per-call Metal cache cleanup. macOS 15 is
the minimum for the pinned OpenCV wheel in the MLX environment.
[OpenCV 5.1.0.95 release files](https://pypi.org/project/opencv-python/5.1.0.95/#files)

An installation with only the older PyTorch d1 cache continues to use it
until setup prepares MLX. The existing PyTorch path also covers Intel macOS,
macOS releases earlier than 15, Linux and Windows. A selected MLX worker
reports initialization and inference errors through the existing scan path.
Reports identify the checkpoint and runtime. Evaluation reuse checks the
actual d1 backend for each role so cached FP16 decisions cannot stand in for
MLX results. The PyTorch MPS memory policy applies whenever the PyTorch path
is selected. [ADR 0104](0104-pytorch-2-15-for-mps-graph-cache.md)

## Alternatives

- Upgrade OCR dependencies to run both models in one interpreter. This needs
  a separate OCR compatibility and quality evaluation and changes the tested
  conditions across platforms.
- Keep PyTorch on Apple Silicon. This preserves the measured FP16 score
  behavior and gives up the measured memory and visual-review savings.
- Start MLX for each request. This would repeatedly load the checkpoint and
  forfeit reuse across OCR review and detector calls.

## Consequences and validation boundary

Apple setups selecting d1 install another Python environment and download the
MLX checkpoint. An existing FP16 cache remains available. OCR and both decision
roles run offline once setup completes. The measured memory reduction includes
the combined sampled scanner and worker footprints.

The reports in PRs #162 and #163 used development data and the experiment's
isolated worker. The full development comparison required by #152 and the
reserved test confirmation are release gates. Linux, Windows, Intel macOS and
CUDA inference are outside the Apple Silicon benchmark.
