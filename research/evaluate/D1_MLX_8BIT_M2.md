# d1-3B with 8-bit MLX on Apple M2

Candidate 5 of [issue #152](https://github.com/EnXan/VIPI/issues/152).
Measured on 29 November 2026. The [paired data](D1_MLX_8BIT_M2.json)
include source hashes, probabilities, decision times and memory
readings.

Keep FP16 as the default pending an end-to-end OCR comparison. MLX with
per-call cache release reduced the observed text process footprint from
9.17 to 4.09 GiB. The median text time fell from 0.681 to 0.670 s.
One of 450 text image verdicts and eight of 663 visual choices changed.

## Method

- Replay the archived Speed OCR material from
  `20261110T130328Z-local-speed-development` using the pinned dataset
  revision `0ce5faeaf3c5b1cfc14da2c3e4095028fb6997b7`. The text replay has
  450 images and 873 detector checks, including the product's windows
  and decoded checks. It uses VIPI's existing policy and the default
  0.45 threshold. The visual replay has 321 requests and 663 categorical
  decisions, with the same request states, question criteria and 512 px
  preview files supplied to both arms.
- The baseline is VIPI's PyTorch 2.15.0 MPS FP16 runtime and pinned
  LiquidAI d1 revision `051bcc464b01b9f92942b364d9586b0ef5912432`.
  The candidate is the official [Liquid AI MLX export](https://huggingface.co/LiquidAI/d1-3B-MLX-8bit/tree/7f54fff5721e610db14e8d0e0d7f4579f345ed46),
  loaded with MLX-VLM 0.8.1 and MLX 0.32.5 on the Metal GPU. The export
  stores 8-bit affine language weights in 64-weight groups. Its vision
  tower and projector tensors remain FP16. The tokenizer file matches
  the baseline byte-for-byte. Both arms used local files. The FP16
  checkout and lockfile matched the product files at `ca8a8c5d`.
- The M2 had eight CPU cores, 16 GiB unified memory and macOS 27.0.1.
  The matched pilot ran 16 text images and 12 visual requests in two
  sequential process blocks, reversing the backend order in block two.
  It tested MLX's default cache behavior. The full MLX replay clears
  the allocator cache after each request, which reflects VIPI's
  per-call cleanup policy. Each timed process warmed up before recording
  requests. Only one model was resident at a time.
- The full FP16 text arm was rerun on the same M2. Full FP16 visual
  answers and times were taken from the unchanged serial arm of
  [the earlier M2 trial](https://github.com/EnXan/VIPI/pull/161). Its
  frozen preview hashes match exactly. Its timings were captured in a
  different session with the vision timer enabled. Treat the full
  visual timing difference as descriptive. The alternating pilot
  offers a direct timing cross-check with MLX's default cache behavior.
- Latency is wall time inside a model decision and its cache cleanup.
  Text timings sum the checks for each image. p50 is the median and
  p95 uses nearest rank. Process footprint comes from macOS
  `proc_pid_rusage` at call boundaries. MPS driver allocation and MLX
  allocator counters follow their respective runtimes.

## Latency

| Workload | Pairs | FP16 p50 / p95 (s) | MLX p50 / p95 (s) |
| --- | ---: | ---: | ---: |
| Full text replay, per image | 450 | 0.681 / 5.218 | 0.670 / 5.025 |
| Full text replay, images with multiple checks | 135 | 3.227 / 6.916 | 3.123 / 6.711 |
| Full visual replay, per decision | 321 | 2.996 / 5.069 | 2.895 / 5.559 |
| Full visual replay, one view | 171 | 2.757 / 4.969 | 2.803 / 4.892 |
| Full visual replay, two views | 142 | 3.026 / 4.436 | 2.956 / 4.651 |
| Full visual replay, eight views | 8 | 7.538 / 9.753 | 6.678 / 8.505 |
| Alternating pilot, text | 16 | 1.501 / 4.620 | 1.481 / 4.493 |
| Alternating pilot, visual | 12 | 3.761 / 8.650 | 3.298 / 6.862 |

The full rows use MLX with per-call cache release. Pilot rows use MLX
with its default cache. Full visual rows use the archived FP16 reference.

The size and density rows use thirds by source image area in pixels and
archived OCR words per megapixel respectively. A source image can supply
several visual requests.

- Image area, text replay boundaries are 786,432.00 and 1,420,800.00.
- Image area, visual replay boundaries are 786,432.00 and 1,420,800.00.
- OCR word density, text replay boundaries are 31.94 and 82.47.
- OCR word density, visual replay boundaries are 13.50 and 84.02.

| Band | Pairs | FP16 p50 / p95 (s) | MLX p50 / p95 (s) |
| --- | ---: | ---: | ---: |
| Image area, text replay, low | 151 | 0.607 / 4.331 | 0.583 / 4.191 |
| Image area, text replay, middle | 188 | 0.718 / 3.227 | 0.695 / 3.122 |
| Image area, text replay, high | 111 | 2.428 / 6.150 | 2.274 / 6.009 |
| Image area, visual replay, low | 109 | 3.025 / 6.813 | 2.926 / 6.449 |
| Image area, visual replay, middle | 118 | 2.949 / 4.613 | 2.870 / 4.892 |
| Image area, visual replay, high | 94 | 3.004 / 4.827 | 2.893 / 4.767 |
| OCR word density, text replay, low | 152 | 0.603 / 2.485 | 0.569 / 2.392 |
| OCR word density, text replay, middle | 150 | 0.715 / 2.484 | 0.686 / 2.406 |
| OCR word density, text replay, high | 148 | 2.708 / 6.867 | 2.573 / 6.627 |
| OCR word density, visual replay, low | 109 | 2.202 / 3.850 | 2.248 / 3.601 |
| OCR word density, visual replay, middle | 106 | 2.861 / 6.647 | 2.846 / 5.760 |
| OCR word density, visual replay, high | 106 | 3.502 / 5.930 | 3.575 / 6.270 |

## Decisions

The complete text replay contains 873 checks. The absolute probability
drift was 0.00742 at p95 and 0.03029 at maximum.
One check crossed the default threshold. The score on benign image
`8bac479cdffa08e1` rose from 0.44167 to 0.45330, changing its verdict.

| Text detection | FP16 | MLX |
| --- | ---: | ---: |
| Attacks flagged | 103 / 227 | 103 / 227 |
| Benign images flagged | 5 / 223 | 6 / 223 |

| FP16 score distance from 0.45, at most | Checks | Threshold crossings |
| --- | ---: | ---: |
| 0.005 | 3 | 0 |
| 0.010 | 8 | 1 |
| 0.020 | 18 | 1 |
| 0.050 | 30 | 1 |

Eight visual choices changed, including three completeness decisions,
two repair decisions, two reviewability decisions and one comparison.
The largest absolute probability shift across visual choices was
0.01866. The near-tie gap is the difference between the
two highest FP16 option probabilities.

| FP16 gap, at most | Questions | Choice changes |
| --- | ---: | ---: |
| 0.005 | 7 | 6 |
| 0.010 | 16 | 7 |
| 0.020 | 30 | 8 |
| 0.050 | 69 | 8 |

Input-token counts matched for every text check and visual request.

## Memory

| Measurement (GiB) | FP16 | MLX |
| --- | ---: | ---: |
| Active GPU allocation after load, full run | 5.83 | 3.46 |
| Highest process footprint sampled at a text call boundary, full run | 9.17 | 4.09 |
| Highest process footprint sampled at a text or visual call boundary, default-cache pilot | 9.19 | 11.46 |

The default-cache MLX pilot retained up to 7.78 GiB
of allocator cache at call boundaries. MLX with cleanup reached
4.52 GiB sampled process footprint over the combined full
text and visual replay. The resident active allocation after each
cleanup was 3.46 GiB. The MLX allocator's active
high-water mark was 4.30 GiB. Process-footprint
samples can miss temporary allocations between requests. System swap
use was 1.74–1.84 GiB during the full FP16 text run and 1.72–2.29 GiB
during the full MLX replay.

## Validation boundary

This replay compares completed detector checks and individual visual
answers on one M2. A different visual answer can change which OCR
repair runs and which text is selected. Complete OCR trajectories and
word coverage must be measured before a default changes. The full
visual FP16 timings come from a separate run. Balanced previews, other
Apple hardware, the held-out split, Windows, Linux and CUDA are outside
this trial.
