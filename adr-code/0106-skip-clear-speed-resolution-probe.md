# ADR 0106: Skip the clear-route resolution probe in Speed

Status: Accepted for implementation, 2026-11-29. Amends the Speed routing of
[ADR 0044](0044-product-research-recovery.md).

## Context and sources

The 1.5× Lanczos pass from [ADR 0042](0042-local-resolution-letter-insertions.md)
can correct missing letters when the original characters, position, native
confidence and language evidence support an insertion. It costs an extra
OCR pass. In the retained Apple M2 `local-speed` development run
`20261110T130328Z`, 279 clear-route results used the pass and zero recorded an
applied text correction. The stored stage timings totaled 150.71 seconds.

A matched seven-image M2 pilot on the pinned development data compared the
proposed rule with the existing pipeline using the same prepared PP-OCRv6
Tiny and 8-bit MLX d1 runtimes. All six clear-route scans saved a probe. The
paired median end-to-end saving was 0.62 seconds. The seventh, an `inspect`
control, kept the probe. All seven pairs matched on OCR text, reference word
coverage, completeness, detector scores and verdicts. [Issue #144](https://github.com/EnXan/VIPI/issues/144)

## Decision

For local `speed` and its `fast` alias, skip resolution probing when existing
routing returns `no_signal`. The 2× pass already excludes this route. Keep
the existing eligibility for `inspect` and `unresolved` and for other
profiles. Source-resolution tiles remain available under their current
conditions. The rule adds no new measurement threshold or public option.

## Alternatives and consequences

Keeping the pass on the clear Speed route preserves an opportunity to fix
isolated missing letters when the quality signals are clear. That benefit
was absent in the retained results. Removing the probe from every Speed
route would also change the branches where the OCR signals are triggered or
unavailable. The measured rule keeps that opportunity on those branches.

## Validation boundary

The same seven images also ran through the product gate with PyTorch 2.15
on MPS on the M2. All seven pairs matched on the measured OCR and detection
outputs. The six clear-route pairs saved a median of 0.86 seconds in the
full scan. The directly timed probe cost 0.49 seconds at the median. Each
image ran once per arm, so the timings describe this sample. The full
development evaluation, reserved confirmation and the Ubuntu reference
runner remain separate measurements. A `no_signal` result records the OCR
routing outcome.
