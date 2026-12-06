# Serial and batched d1 vision tiles on Apple M2

Candidate 3 of [issue #152](https://github.com/EnXan/VIPI/issues/152).
Measured on 29 November 2026. The [paired data](D1_VISION_TILES_M2.json)
contain the input hashes, answers, times and sampled memory.

Keep serial vision encoding for now. Batching saved 7.82 s across 321
visual decisions (0.77% of serial time). The typical paired gain was
11 ms. The eight-view orientation requests benefited most, saving
245 ms per decision at the paired median. The two arms returned
identical answers and probabilities for all 663 questions.

## Method and execution

- Replay the frozen Speed OCR decisions from
  `20261110T130328Z-local-speed-development` using dataset revision
  `0ce5faeaf3c5b1cfc14da2c3e4095028fb6997b7`. Of 450 development images,
  171 had archived visual requests. The other 279 had no visual work
  to replay. Each arm received the same serialized request and the
  same stored preview PNGs. Each preview had a 512 px size target.
- The serial arm used VIPI's existing vision wrapper. The candidate
  called the same eager vision tower with all tiles in one forward
  pass. Both arms kept the production language attention,
  synchronization and cache cleanup. The source and lockfile matched
  baseline `ca8a8c5d`. The actual checkout was `73334819`.
- The first arm alternated per request. Each process warmed both arms
  on two requests before timing. Seven pairs ran before the transfer
  to Terminal and 314 after it. The median results after the transfer
  were 2.992 s serial and 2.957 s batched.
- Measure wall time for the complete d1 visual decision, including
  model input processing and cleanup. Use Metal events around the
  encoder. OCR recognition and scanning the full image are outside
  the timed boundaries. p50 is the median and p95 uses nearest rank.
- The M2 had eight CPU cores, 16 GiB unified memory and macOS 27.0.1.
  LiquidAI d1-3B (`051bcc464b01b9f92942b364d9586b0ef5912432`) ran on MPS
  in FP16, with PyTorch 2.15.0, torchvision 0.29.2 and Transformers
  5.22.2. Observed swap use was 1.00–2.88 GiB and available memory
  was 1.68–4.88 GiB at request boundaries.

## Warm latency

Each cell gives p50 / p95 in seconds. All 321 pairs completed. The
one-, two- and eight-preview requests produced one, two and eight
encoder tiles respectively.

| Preview images | Pairs | Encoder serial | Encoder batch | Decision serial | Decision batch |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 321 | 0.589 / 1.166 | 0.588 / 1.124 | 2.996 / 5.069 | 2.963 / 5.039 |
| One | 171 | 0.410 / 0.591 | 0.410 / 0.590 | 2.757 / 4.969 | 2.761 / 4.971 |
| Two | 142 | 0.797 / 1.169 | 0.768 / 1.124 | 3.026 / 4.436 | 2.993 / 4.397 |
| Eight | 8 | 3.317 / 4.616 | 3.054 / 4.314 | 7.538 / 9.753 | 7.278 / 9.457 |

Batching was faster in 138 of 142 two-view requests and every eight-view
request. The paired median gains for the entire decision were 32 ms and
245 ms respectively. The eight-view p95 is the maximum of eight samples.

The next table sums the recorded d1 decision times for each source image
that had visual work. The pixel-area boundaries are 855,040 and 1,440,000.
Text density uses the archived selected OCR words per megapixel, with
boundaries at 11.43 and 81.38.

| Source images | Images | Serial p50 / p95 (s) | Batch p50 / p95 (s) |
| --- | ---: | ---: | ---: |
| All with visual requests | 171 | 5.927 / 12.228 | 5.905 / 11.991 |
| Small | 58 | 6.072 / 13.796 | 6.031 / 13.662 |
| Medium | 57 | 6.158 / 12.294 | 6.110 / 12.043 |
| Large | 56 | 3.988 / 8.979 | 3.983 / 8.937 |
| Low text density | 58 | 3.965 / 8.206 | 3.950 / 8.101 |
| Middle text density | 57 | 5.527 / 13.796 | 5.506 / 13.662 |
| High text density | 56 | 6.977 / 12.705 | 6.960 / 12.682 |

## Decision parity

All choices, confidence values and probability distributions matched
exactly, as did each request's input token count. These are categorical
OCR review decisions. Near ties are measured by the serial gap between
the two highest probabilities.

| At or below this gap | Questions | Choice changes |
| --- | ---: | ---: |
| 0.005 | 7 | 0 |
| 0.010 | 16 | 0 |
| 0.020 | 30 | 0 |
| 0.050 | 69 | 0 |

## MPS driver memory

| Highest observed reading | Serial (GiB) | Batch (GiB) |
| --- | ---: | ---: |
| Any decision | 9.884 | 9.851 |
| Two-view decisions | 8.865 | 8.890 |
| Eight-view decisions | 8.865 | 8.841 |
| After production cleanup | 6.857 | 6.857 |

Both overall peaks occurred on the same one-view request
(`4c0dcba21360738e-0001`). Individual paired peaks varied by up to about
1 GiB in either direction. The sampler reads process-wide MPS driver
allocation about every 25 ms and at boundaries. Brief peaks can fall
between samples. The shared process also retains allocator state between
arms.

## Validation boundary

The replay measures the exact archived Speed requests on this M2 with
PyTorch 2.15.0. It covers the vision scheduler and its effect on visual
answers. It does not measure new OCR trajectories, 1024 px Balanced
previews, complete scan verdicts, other Apple hardware, Windows, Linux
or CUDA.
