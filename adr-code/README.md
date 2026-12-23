# Code and design decisions

Record important implementation, architecture and design decisions here. Use
English and include **context and sources**, **decision**, **alternatives**,
**consequences**, and **validation boundary**. Identify accepted decisions and
proposals accurately; recording behavior does not prove that it is justified.
Temporary planning and review queues belong in `.llm-plans/`.

| ADR | Decision |
| --- | --- |
| [0001](0001-evidence-and-review-workflow.md) | Evidence-based, minimal implementation and one-concept review workflow |
| [0003](0003-public-cli-contract.md) | Two-command CLI, explicit model setup, committed-image diffs and score policy; threshold default amended by 0075 |
| [0006](0006-apache-2-license.md) | Apache License 2.0 for VIPI's original code and documentation |
| [0012](0012-hugging-face-evaluation-dataset.md) | Maintainer-reviewed Hugging Face dataset and pinned local downloads |
| [0020](0020-ocr-assembly-geometry-and-reading-order.md) | Oriented OCR line matching and paragraph column order, implemented for review |
| [0028](0028-independent-ocr-payload-regions.md) | Tolerant word coverage with independent visual groups and group integrity (for evaluation runs revised by 0068) |
| [0034](0034-expanded-priority-ocr-signals.md) | Expand the research priority cascade (replaces 0033) |
| [0036](0036-layout-repair-research-trial.md) | Revert signal-context experiment and test layout repair (replaces 0035) |
| [0037](0037-guarded-upscale-research-trial.md) | Trial a guarded upscaled OCR candidate |
| [0039](0039-revert-group-wise-ocr-comparison.md) | Revert the group-wise OCR comparison trial (replaces 0038) |
| [0040](0040-ambiguous-line-retry-trial.md) | Test a line-level retry for ambiguous OCR characters |
| [0041](0041-missing-text-separate-evidence-trial.md) | Trial missing-text probes and separate OCR evidence |
| [0042](0042-local-resolution-letter-insertions.md) | Trial local missing-letter corrections from a resolution probe |
| [0044](0044-product-research-recovery.md) | Shared product recovery and full local/cloud execution (replaces 0021, 0027 and 0043) |
| [0046](0046-product-ocr-benchmark.md) | Reproducible live product OCR benchmark and explicit reporting denominators |
| [0047](0047-cloud-decision-image-resolution.md) | Preserve full-resolution images for cloud decisions |
| [0048](0048-separate-ocr-completeness-and-repair.md) | Separate OCR completeness from repair selection |
| [0049](0049-provider-specific-confidence-validation.md) | Validate provider confidence against OCR reference outcomes |
| [0051](0051-combined-evaluation-catalog.md) | One combined evaluation catalog with an editable vocabulary (draft tooling) |
| [0052](0052-reproducible-enterprise-attack-images.md) | Reproducible product-view attack screenshots and screenshot-backed Anamorpher scaling |
| [0053](0053-one-evaluation-dataset.md) | One dataset layout (`catalog.json`, `vocabulary.json`, `images/`) replacing the two catalogs |
| [0054](0054-evaluation-runs-and-baseline.md) | Evaluation runs of product scan configurations against a saved baseline (replaces 0050) |
| [0055](0055-workbench-without-research-model-tools.md) | A product-only workbench without research model tools (replaces 0014, 0017, 0018, 0019, 0024, 0026) |
| [0056](0056-contribute-only-changes.md) | Contributors add or generate images locally and submit only their changes |
| [0057](0057-jev-detector-configurations.md) | Jev detector configurations for evaluation (amends 0054) |
| [0058](0058-reuse-ocr-across-runs.md) | Reuse OCR and detection results across evaluation runs |
| [0060](0060-model-identity-per-used-entry.md) | Model identity covers only the registry entries a configuration uses (amends 0054) |
| [0062](0062-record-execution-devices.md) | Record where an evaluation run executed: host and device per component |
| [0064](0064-never-reuse-failed-detections.md) | Never reuse a detection that failed (extends 0058) |
| [0065](0065-clef-flash-replaces-clef.md) | Clef-Flash replaces Clef as the local quality model (replaces 0059) |
| [0066](0066-parallel-evaluations.md) | Parallel evaluations in the workbench, with a warning before local runs overlap |
| [0067](0067-remove-retired-scan-paths.md) | Product/research boundaries and shared recovery without retired scan paths (replaces 0002 and 0045) |
| [0068](0068-position-free-benchmark-scoring.md) | Position-free scoring of unordered references in evaluation runs, and offline rescoring |
| [0069](0069-workbench-request-boundaries.md) | Confined evaluation paths, fixed HTTP error messages and image previews without blob URLs |
| [0070](0070-action-setup-only-for-selected-images.md) | GitHub Action prepares models only when images are selected, without a model cache; installation replaced by 0073 |
| [0071](0071-scan-verdict-and-final-ocr-completeness.md) | Binary scan verdict, injection probability and a final OCR completeness flag (amends 0054) |
| [0072](0072-exclusions-in-git-diff-scans.md) | Diff scans and the Action apply user exclusions, reading `.vipiignore` from the base commit |
| [0073](0073-github-action-in-its-own-repository.md) | GitHub Action moves to its own repository, installs a pinned PyPI release and selects via `vipi scan --list-only` |
| [0074](0074-detector-only-evaluation-on-retained-ocr-text.md) | Evaluate one detector on the OCR text retained by an earlier run, without OCR and apart from the baselines |
| [0075](0075-calibrated-default-thresholds-for-local-detectors.md) | Calibrated default thresholds: 40 for d1, 8 for Clef-Flash, 80 for the other detectors (amends 0003); d1 default amended by 0077; Wolf Defender 40 by 0087 |
| [0076](0076-action-threshold-follows-detector-default.md) | The Action's threshold input follows VIPI's detector default; v1 defaults rule narrowed (amends 0073) |
| [0077](0077-sentence-windows-for-local-decision-models.md) | d1 and Clef-Flash also check sentence windows of up to 80 words, one about every 40 words; d1 defaults to 45 (amends 0075) |
| [0079](0079-decode-base64-in-ocr-text.md) | Every detector also checks the repaired plaintext of base64 strings in the OCR text |
| [0080](0080-explicit-attention-for-local-d1-on-mps.md) | Local d1 on MPS computes attention with explicit operations, because MPS SDPA keeps driver memory per input shape (amends 0044) |
| [0082](0082-cloud-image-check-without-image-only-scans.md) | Jev and Luna whole-image check only inside cloud scans; `--image-only` removed (replaces 0081) |
| [0083](0083-image-metadata-reading.md) | Text in PNG, JPEG and WebP metadata is a detector reading; unreadable metadata leaves a scan incomplete (amends 0071) |
| [0084](0084-barcode-reading.md) | QR and barcode payloads decoded with zxing-cpp are a detector reading; URLs are never fetched (amends 0071) |
| [0085](0085-transparency-views.md) | Images with transparent pixels are also scanned on black and with alpha dropped (amends 0071, 0082) |
| [0086](0086-sequential-weight-loading.md) | Local weights load sequentially because threaded loading can deadlock in safetensors; interrupted benchmarks terminate their worker |
| [0087](0087-wolf-defender-replaces-prompt-guard.md) | Wolf Defender small replaces Prompt Guard 2 as the local text classifier, default threshold 40; its evaluation configurations replace 0061's (replaces 0061, amends 0075) |
| [0088](0088-legacy-openstego-reading.md) | Plaintext in supported legacy OpenStego PNGs is a detector reading (amends 0071) |
| [0089](0089-openstego-random-lsb-reading.md) | Plaintext in supported OpenStego RandomLSB v2 PNGs is a detector reading (extends 0088) |
| [0090](0090-declared-png-lsb-layouts.md) | An opt-in scan checks text previews from caller-declared headerless PNG layouts (amends 0071) |
| [0091](0091-png-lsb-statistics.md) | An opt-in scan reports original PNG low-bit sample-pair statistics for forensic review |
| [0092](0092-caller-context-cases-as-tasks.md) | Caller-context cases are image-specific caller tasks with swapped controls, without test-data wording |
| [0093](0093-fixture-editor.md) | The workbench Editor composes visible layers in the browser; the server writes hidden channels (metadata, scaling, transparency, steganography, SVG source; codes are drawn from zxing-cpp) and reads them back with VIPI |
| [0094](0094-metadata-reader-corrections.md) | Metadata reading parses every PNG text chunk, keeps XMP text nodes whole and decodes UTF-8 in ASCII EXIF tags (amends 0083) |
| [0095](0095-scan-percentage.md) | `vipi scan` shows the run's percentage in its status line, moving by time per file (pass counts were too coarse) |
| [0096](0096-fixture-mcp-server.md) | MCP server with the fixture editor's functions: same recipe format, Pillow renderer, output folder only, cloud scans opt-in |
| [0097](0097-action-pr-comment-on-by-default.md) | The Action posts its PR comment by default (`pr-comment: true`); without write permission it only warns; ships with `v5.0.0` |
| [0098](0098-workbench-light-and-dark-themes.md) | The workbench has a light (paper) and a dark (graphite) theme with semantic tokens and one muted petrol accent for actions; it follows the system unless the topbar toggle stores a choice |
| [0099](0099-dataset-sync-moves-the-pin.md) | An entry already on `main` in your version is no conflict; **Sync with main** replays your dataset changes onto `main` field by field, fetches new images and moves the pin in `research/dataset.json`; revises the conflict rule of ADR 0056 |
| [0100](0100-editor-adds-to-the-dataset.md) | **Add to dataset** in the Editor writes the image into `research/dataset` as an unreviewed entry with the editor's label, known obfuscation and visible text as OCR reference; a dialog asks for the content type and confirms source and license |
| [0101](0101-svg-inputs-and-content-credentials.md) | SVG source and safe rendering, with structured text from embedded C2PA manifests (replaces 0078, amends 0003 and 0071) |
| [0102](0102-guarded-macos-screenshots.md) | Local MCP screenshot capture releases the original PNG unless the Speed scan has a finding |
| [0103](0103-one-benchmark-worker-per-configuration.md) | One benchmark worker per configuration instead of a new local worker every four images (amends 0046) |
| [0104](0104-pytorch-2-15-for-mps-graph-cache.md) | PyTorch 2.15 so that `torch.mps.empty_cache()` also releases per-shape MPS graphs (amends 0080) |
| [0105](0105-8-bit-mlx-d1-on-apple-silicon.md) | Prepared local d1 on Apple Silicon uses the pinned 8-bit MLX export in a separate offline worker |
| [0106](0106-skip-clear-speed-resolution-probe.md) | Local Speed and its Fast alias skip the 1.5× OCR probe on the `no_signal` route (amends 0044) |
| [0107](0107-python-versions-and-headless-ocr.md) | Support Python 3.12 through 3.14 with version-specific OCR pins and headless OpenCV |
| [0108](0108-computer-use-screenshot-hooks.md) | Automatic local MCP hook scans the host's Computer Use screenshot with a prewarmed, bounded single-pass check |
| [0111](0111-pypi-screenshot-guard-setup.md) | One setup command installs the screenshot guard from PyPI into a persistent runtime |
| [0112](0112-claude-screenshot-warning-plugin.md) | An optional Claude Code mod shows the VIPI block above the prompt |
| [0113](0113-claude-browser-screenshots.md) | Scan inline images from Claude Desktop's built-in browser with the existing screenshot guard |
| [0114](0114-update-vipi-and-host-integrations.md) | Update the uv-installed CLI, configured screenshot guards and the Claude warning plugin together |
| [0115](0115-uninstall-vipi-and-host-integrations.md) | Remove VIPI-owned registrations, runtimes, and caches, with explicit removal of saved scan runs |
| [0116](0116-codex-local-image-guard.md) | Check local Codex `view_image` requests with the existing screenshot scanner before they run |
| [0117](0117-claude-read-image-guard.md) | Check image files opened with Claude Code's `Read` by scanning the tool result, and queue images that arrive together (amends 0108) |
| [0118](0118-block-images-only-on-a-finding.md) | Screenshot guards block only images with a finding; unchecked images pass (amends 0102, 0108 and 0116) |

When revising an agreed decision, write its replacement with a summary of the
old ADR (identifier, decision, rationale and reason for revision), then delete
the old file and update this index and links. Do not remove the old record before
carrying its summary forward. This replacement rule follows the user's explicit
request; retaining superseded files was considered and not selected.
