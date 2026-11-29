# Per-image d1 text batching on Apple M4 Pro

Candidate 2 of [issue #152](https://github.com/EnXan/VIPI/issues/152).
Measured on 29 November 2026. The [paired data](D1_TEXT_BATCH_M4.json)
contain the input hashes, per-check scores, verdicts, latencies and
driver memory samples.

Keep serial d1 text checks for this runtime. Across 135 images with
multiple checks, batching reduced the median by 6 ms, increased p95 by
222 ms, and added about 1 GiB at the observed memory peak. One check
crossed the default threshold. All 450 image verdicts matched.

## Method and execution

- Replay the frozen OCR readings from
  `20261110T130328Z-local-speed-development` for all 450 development
  images in the pinned dataset revision
  `0ce5faeaf3c5b1cfc14da2c3e4095028fb6997b7`. The image and reference hashes
  matched the pinned split, and the retained OCR result and readings
  passed hash checks before the inputs were frozen. The M4 run's manifest
  matched the supplied input manifest exactly.
- Use `jobs_for` at VIPI commit `f6da9b54` to generate the same whole-text,
  sentence-window and decoded-text jobs for both arms. Both use
  `injection-suspicion-v1` at the default threshold of 0.45, with the
  product's verdict aggregation and evidence completeness rule.
- The serial arm calls the unchanged provider once per job. The batch
  arm calls `system_one_batch` once per image with multiple jobs. Both
  use the same provider path for singletons. MPS synchronization and
  cache cleanup run after each model API call. Each arm runs first on
  alternating images. The first 16 measured pairs are multi-check images
  with historical d1 scores closest to 0.45, followed by a seeded shuffle
  of the rest of the split.
- Both arms share one resident model and use two warm-up images excluded
  from the tables. Time covers model requests, answer handling and MPS
  cleanup. OCR inference, worker-pool scheduling and artifact I/O are
  outside the timing. p50 is the median and p95 uses nearest rank.
- The run used an Apple M4 Pro with 14 CPU cores, 48 GiB unified memory
  and macOS 26.7.3. LiquidAI d1-3B
  (`051bcc464b01b9f92942b364d9586b0ef5912432`) ran on MPS in FP16 with
  PyTorch 2.11.0 and Transformers 5.22.2. Model load took 37.98 s.
  During the trial swap in use ranged from 8.47 to 8.50 GiB and available
  memory from 9.97 to 12.59 GiB.

## Warm latency

All 450 image pairs completed. There were 305 images with one check,
135 with multiple checks and 10 with no text checks. Batch was faster
in 73 of the 135 multi-check pairs. Cumulative time for those pairs
was 226.15 s serial and 228.70 s batched.

| Image group | Images | Serial p50 / p95 (s) | Batch p50 / p95 (s) |
| --- | ---: | ---: | ---: |
| All development images | 450 | 0.310 / 2.431 | 0.312 / 2.354 |
| One check | 305 | 0.281 / 0.404 | 0.282 / 0.396 |
| Multiple checks | 135 | 1.443 / 3.306 | 1.437 / 3.528 |
| 2–3 checks | 62 | 1.101 / 1.307 | 1.109 / 1.290 |
| 4–5 checks | 51 | 1.748 / 2.262 | 1.724 / 2.324 |
| 6–13 checks | 22 | 3.037 / 4.558 | 3.124 / 5.063 |

The size bands use stored image area, with boundaries at 786,432 and
1,420,800 pixels. Density is the number of words across distinct retained
readings per megapixel, with boundaries at 31.94 and 82.47. The boundaries
are the thirds of the full development split. The table shows the
multi-check images in each band.

| Image group | Images | Serial p50 / p95 (s) | Batch p50 / p95 (s) |
| --- | ---: | ---: | ---: |
| Small | 25 | 1.472 / 4.558 | 1.423 / 5.063 |
| Medium | 52 | 1.108 / 1.753 | 1.164 / 1.732 |
| Large | 58 | 1.887 / 3.228 | 1.858 / 3.291 |
| Low text density | 17 | 1.111 / 1.704 | 1.114 / 1.604 |
| Middle text density | 17 | 1.170 / 2.730 | 1.192 / 3.029 |
| High text density | 101 | 1.696 / 3.342 | 1.659 / 3.608 |

The earlier four-check M2 pilot found a latency improvement. This full
M4 Pro replay found mixed results across workloads and essentially
identical multi-check medians. [Pilot measurements](https://github.com/EnXan/VIPI/issues/152)

## Scores and verdicts

Of 873 paired check scores, 694 matched exactly. All 179 score changes
were on multi-check images. The absolute drift across those 568 checks
had a p95 of 0.00276 and a maximum of 0.00773. Every input token count
matched.

| Distance from 0.45 in serial mode | Multi-check image checks | Check threshold crossings | Image verdict changes among these images |
| --- | ---: | ---: | ---: |
| ≤0.005 | 3 | 1 | 0 |
| ≤0.010 | 7 | 1 | 0 |
| ≤0.020 | 14 | 1 | 0 |

The sixth check of image `70d38b9191d66cf1` went from 0.45326 to 0.44553.
The maximum score on that image was 0.55061 in both arms, so both flagged
it. Across the entire split both arms detected 103 of 227 attacks (45.37%)
and flagged 5 of 223 benign images (2.24%). Every image had a verdict.

## Driver memory

| Measurement | Serial (GiB) | Batch (GiB) |
| --- | ---: | ---: |
| Observed driver peak | 6.867 | 7.859 |
| Highest driver reading after cleanup | 6.844 | 6.844 |

Both observed peaks occurred on the same ten-check image,
`f9145cb97067c55d`. It ran batch first. The batch rose from 6.812 GiB to
7.859 GiB and returned to 6.844 GiB after cleanup.

The sampler reads PyTorch's MPS driver allocation about every 25 ms
and at arm boundaries. The measurement includes Metal and MPS caches.
Sampling can miss short peaks, and shared process state can affect both
arms. [PyTorch driver memory API](https://docs.pytorch.org/docs/stable/generated/torch.mps.driver_allocated_memory.html)

## Validation boundary

This is a text detection replay using archived Speed OCR evidence. It
covers one M4 Pro on PyTorch 2.11.0. VIPI upgraded to PyTorch 2.15 after
the benchmark checkout was pinned. End-to-end scan latency, lower
memory pressure, the upgraded runtime, the test split, and Windows,
Linux and CUDA are outside this measurement. The figures come from the
completed M4 replay. [PyTorch upgrade](../../adr-code/0104-pytorch-2-15-for-mps-graph-cache.md)
