# CoreML trial for Balanced OCR on Apple M2

Measured 28–29 November 2026 (Europe/Berlin). [Issue #152](https://github.com/EnXan/VIPI/issues/152), candidate 1.
The [per-image data](COREML_BALANCED_M2.json) retain the input hashes, order, latencies and scores.

Keep CPU for Balanced on the tested M2. Warm native recognition took 2.33×
as long at the median with CoreML, with matching adaptive OCR output.

## Method

- Both arms ran the same OCR recovery code at `f6da9b545c0d678e96b031836611702e83a2b7f4`.
  CPU is the backend selected by `OcrSession`. The CoreML arm used the
  existing `create_engine(..., backend="coreml")` configuration. Each arm kept
  one PP-OCRv6 Small engine loaded, with eight ONNX Runtime intra-op threads
  and one inter-op thread. CoreML used MLProgram, all compute units, dynamic
  input shapes, model cache and full-precision GPU accumulation.
- The images and references came from the pinned dataset revision
  `0ce5faeaf3c5b1cfc14da2c3e4095028fb6997b7`. The development split was checked
  against the image hashes. The sample was stratified by thirds of image area
  and annotated reference words per megapixel. Density is a proxy whose
  reference scope varies by image. Seed 152 selected two images per
  area-by-density cell for native recognition. The first from each cell went
  through adaptive recovery and three separate images warmed that pipeline.
- Each image ran serially on both backends, alternating the first backend.
  A second native sweep reversed the first backend for each image. The
  warm native table uses that repeated sweep. Native timing covers
  `RapidEngine.recognize` on the same decoded raster. Adaptive timing
  covers `vipi.ocr.recovery.pipeline.extract`, including decoding, OCR passes,
  visual review and artifact writing. Setup and warmup are excluded from both
  tables. p50 is the median. p95 uses nearest rank, so for these sample sizes
  it is the observed maximum.
- Both arms used the same already loaded d1-3B for adaptive visual review.
  Final output was compared byte-for-byte and scored using the repository's
  evaluation-v4 reference word metric. The completeness comparison uses
  the product's three-state `ocr_incomplete` field.

## Execution

Apple M2, eight CPU cores, 16 GiB unified memory, macOS 27.0.1 (26A434) and
Python 3.12.2. RapidOCR 3.10.0 and ONNX Runtime 1.23.2 ran all three OCR
models. d1-3B (`051bcc464b01b9f92942b364d9586b0ef5912432`) used MPS/FP16
with Torch 2.11.0 and Transformers 5.22.2. It loaded in 25.19 s. The three
CPU sessions initialized in 0.50 s. CoreML needed 7.96 s with an empty
ONNX Runtime model cache, including model conversion, compilation and load.

The CPU arm registered only the CPU execution provider. The CoreML arm
registered both providers for all three models. ONNX Runtime reported the
following counts when assigning the graphs to CoreML. Nodes outside CoreML
are counted at graph partitioning and remain on the CPU.

| Model | CoreML partitions | Nodes in CoreML / graph nodes | Nodes outside CoreML |
| --- | ---: | ---: | ---: |
| Text detector | 11 | 223 / 242 | 19 |
| Orientation classifier | 32 | 70 / 104 | 34 |
| Text recognizer | 14 | 262 / 283 | 21 |

A separate inspection of the 57 cached partitions with Apple’s
[compute-plan API](https://developer.apple.com/documentation/coreml/mlcomputeplan-85vdw)
reported CPU as the preferred device for every operation with a placement
entry. There were 204 such operations in the detector, 68 in the classifier
and 252 in the recognizer. The plan supplied no device for another 656, 234
and 541 operations respectively. These counts describe the compiled plan.
Actual GPU or Neural Engine execution was unverified.

## Latency

Area bands were ≤0.786 MP, >0.786 to 1.421 MP, and >1.421 MP. Density
bands were ≤13.57, >13.57 to 43.40, and >43.40 annotated words per MP.
Each cell shows warm p50 / p95 in seconds.

| Stratum | Native CPU | Native CoreML | Adaptive CPU | Adaptive CoreML |
| --- | ---: | ---: | ---: | ---: |
| All | 0.82 / 3.06 | 1.90 / 6.88 | 3.55 / 198.23 | 7.23 / 377.11 |
| Small images | 0.51 / 1.07 | 1.46 / 1.86 | 0.86 / 198.23 | 2.73 / 377.11 |
| Medium images | 0.82 / 0.94 | 1.95 / 2.21 | 2.58 / 3.55 | 6.95 / 7.23 |
| Large images | 1.48 / 3.06 | 3.79 / 6.88 | 6.63 / 22.64 | 18.08 / 72.60 |
| Low reference density | 0.85 / 1.93 | 1.74 / 5.38 | 22.64 / 198.23 | 72.60 / 377.11 |
| Middle reference density | 0.75 / 2.06 | 1.89 / 5.01 | 3.55 / 6.24 | 6.95 / 15.75 |
| High reference density | 0.82 / 3.06 | 2.07 / 6.88 | 2.58 / 6.63 | 7.23 / 18.08 |

The native results include 18 paired images, six per marginal stratum.
Adaptive recovery includes nine paired images, three per marginal stratum.
All pairs completed.
The recognizer accounted for a median of 1.14 s of ONNX calls per image on
CoreML and 0.56 s on CPU. The detector medians were 0.79 and 0.24 s, and
the orientation classifier medians were 0.08 and 0.02 s, respectively.

The longest adaptive pair took 198.23 s on CPU and 377.11 s on CoreML. Its
two d1 decisions accounted for 185.94 s and 334.35 s, respectively, with the
same d1 model and device. Across the seven pairs that needed no d1 review,
the adaptive median was 2.58 s on CPU and 6.95 s on CoreML.

### First use of a tensor shape

For each model and tensor shape, the first ONNX call was compared with the
median of later calls of that shape. The difference includes any
specialization, allocator or system effects. The trace exposes elapsed calls,
so an isolated per-shape compilation time remains unmeasured.

| Model | Paired shapes per backend | CoreML first call p50 / p95 | CoreML first-use penalty p50 / p95 | CPU first-use penalty p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| Text detector | 14 | 872.75 / 2,858.87 ms | 3.47 / 797.96 ms | 22.37 / 92.46 ms |
| Orientation classifier | 6 | 34.16 / 2,767.07 ms | 2.13 / 2,744.20 ms | 1.83 / 9.86 ms |
| Text recognizer | 36 | 388.90 / 1,578.82 ms | 7.34 / 235.69 ms | 1.80 / 30.86 ms |

The first-use classifier tail was concentrated in one shape. Warm recognition
still showed a slowdown after the entire input set had run once on each
backend.

## Selected text and completeness

Native text matched in 18/18 warm pairs. All 9/9 adaptive pairs selected
the same attempt and produced byte-identical final text. Both backends
covered 243/249 annotated reference words (97.59%) using tolerant matching
and 235/249 (94.38%) using exact matching. The product marked two images
complete per backend. The three-state result was unknown for the other seven
because the pipeline did not request a visual review.

## Validation boundary

Swap in use ranged from 11.91 to 21.93 GiB during the trial. Available memory
ranged from 2.51 to 5.18 GiB. Both engines were resident alongside d1.
The variation in d1 times contributes to the adaptive tail. The repeated
native sweep provides the direct comparison of recognition backends.

The trial covers OCR for the primary image. Final injection detection,
additional transparency views, Tiny and Medium OCR weights, other Apple
hardware, and Windows, Linux and CUDA remain outside the measured sample.
