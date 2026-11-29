# ADR 0104: PyTorch 2.15 so that MPS graph state is released

Status: Accepted for implementation and review, 2026-11-29. Changes the
`detector-local` runtime pins; amends the MPS runtime of
[ADR 0080](0080-explicit-attention-for-local-d1-on-mps.md).

## Context and sources

With one evaluation worker per configuration
([ADR 0103](0103-one-benchmark-worker-per-configuration.md)), a 450-image
`local-speed` development run on an Apple M4 Pro (48 GB, PyTorch 2.11.0) grew the
worker's malloc heap from 0.57 to 5.49 GB, about 11 MB per image, without being
released. Its physical footprint rose from 8.3 to 13.9 GB, with a peak of 14.5 GB.
MPS driver memory stayed at 6.79–6.96 GB, MPS tensors at 5.82 GB (the d1
weights), and Python blocks and objects were flat. Latency did not degrade.
On a 16 GB Apple M2 the same growth leaves little headroom.

Measurements on the M2 (macOS, MPS/FP16):

- PP-OCRv6 Tiny alone over 100 development images at 1× and 1.5× in one
  process: no growth (heap at most 0.30 GB), with or without ONNX Runtime
  memory patterns. OCR is not the cause.
- d1 text checks with 40 new input lengths added 302 MiB of heap (7.6 MiB per
  call), and 40 calls of one repeated length added 2 MiB.
- Plain PyTorch 2.11.0 on MPS (matmul and softmax over 60 new sequence
  lengths) added 2.52 MiB per new shape and nothing per repeated shape, and
  2.39 MiB per new shape with `torch.mps.empty_cache()` after every call.

PyTorch caches one compiled MPS graph per operation and input shape in
`MPSGraphCache`. In v2.11.0 and v2.12.0 this cache has no clear method, and
`torch.mps.empty_cache()` releases only the allocator. From v2.13.0,
`MPSHooks::emptyCache()` also calls `MPSGraphCache::getInstance()->clear()`
(source at tags v2.13.0 and v2.15.0 in pytorch/pytorch).
`LocalDecisionModel.ask` already calls `torch.mps.empty_cache()` after every
local decision. Hugging Face's Apple Silicon guide states the same 2.13
requirement for clearing the graph cache.

With PyTorch 2.15.0 and torchvision 0.29.2 (released together on 2026-10-28;
torchvision requires `torch>=2.14.0`) in a temporary overlay environment on the
M2:

| Probe | PyTorch 2.11.0 | PyTorch 2.15.0 |
| --- | --- | --- |
| d1, 40 new input lengths | +302 MiB, 36 s | +0 MiB, 33 s |
| d1, 40 repeated input lengths | +2 MiB, 25 s | +0 MiB, 24 s |
| Plain PyTorch, `empty_cache()` per call, new shapes | +2.39 MiB, 31 ms | ±0 MiB, 20 ms |
| Plain PyTorch, `empty_cache()` per call, repeated shape | ±0 MiB, 1.7 ms | ±0 MiB, 9.0 ms |

Clearing the cache recompiles graphs on the next call, which costs time in the
plain operations. For d1 the recompilation was not measurable next to a 3B
forward pass. Over the same 81 d1 text checks, scores differed by at most 0.0041
(mean 0.00025), with no verdict change at the 0.45 threshold. All 81 synthetic
texts scored 0.12–0.17.

## Decision

Pin `torch==2.15.0` and `torchvision==0.29.2` in `detector-local`, on every
platform; Linux and Windows continue to use the CPU wheels of the PyTorch index.
Keep `torch.mps.empty_cache()` after every local decision, which from this
version also releases the per-shape graphs. No VIPI code changes.

## Alternatives

- Pad d1 inputs to a few length buckets: bounds the number of graphs on any
  PyTorch version, but changes inputs, needs FP16 parity work, and image tiles
  vary in shape as well.
- Restart evaluation workers above a heap level: limits evaluations only, not
  the long-running screenshot guard, and needs a threshold.
- Pin 2.13.0, the first version with the fix: none of 2.13 and 2.14 was
  measured; 2.15.0 is the current release and the one tested.
- Keep 2.11.0: the heap grows by about 11 MB per scanned image in every
  long-running local process.

## Consequences

Long-running local processes no longer accumulate MPS graph state. A local
decision may recompile graphs it compiled before; measured d1 latency did not
change. The package versions are part of evaluation provenance, so earlier
local runs no longer match for OCR and detection reuse, and saved baselines
compare against a different runtime. Evaluation numbers published for 2.11.0
remain valid for that runtime only.

## Validation boundary

Measured on one M2 with high system swap: the overlay probes above, the unit,
integration and research tests, the MPS memory tests from ADR 0080, and a CLI
scan of the bundled examples with the locked 2.15.0 environment. Not yet
measured: the full development split with PyTorch 2.15.0, including scores near
the threshold, visual decisions with images, Clef-Flash and Wolf Defender;
memory over a complete run; CUDA, CPU-only Linux and Windows.
