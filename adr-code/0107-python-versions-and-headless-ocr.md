# ADR 0107: Python 3.12 through 3.14 and headless OCR

Status: Accepted for implementation, 2026-12-02.

## Context and sources

VIPI declared Python 3.12 only. The LiteLLM 1.112.0 gateway image uses Python
3.13. Expanding the range alone leaves the NumPy 1.26.4 wheel unavailable on
3.13 and the ONNX Runtime 1.23.2 wheels unavailable on 3.14. In the LiteLLM
image, importing the GUI OpenCV wheel also fails because `libGL.so.1` is absent.
[LiteLLM Dockerfile](https://github.com/BerriAI/litellm/blob/main/litellm/deploy/docker/Dockerfile) · [NumPy 1.26.4](https://numpy.org/doc/stable/release/1.26.4-notes.html) · [ONNX Runtime 1.23.2](https://pypi.org/project/onnxruntime/1.23.2/)

## Decision

Declare Python `>=3.12,<3.15`. Keep NumPy 1.26.4 on 3.12 and use 2.5.5 on 3.13
and 3.14. Keep ONNX Runtime 1.23.2 on 3.12 and 3.13. On 3.14, pin CPU ONNX
Runtime to 1.24.2 and CUDA ONNX Runtime to 1.24.1. Use only the headless OpenCV
4.11.0.86 distribution in the OCR extras. VIPI uses OpenCV for image processing,
and RapidOCR also depends on the headless distribution. Lock PyYAML 6.0.3 to
pick up Python 3.14 wheels. Run the existing Ubuntu checks on each supported
minor version and build each release's distributions once.
[NumPy 2.5.5](https://numpy.org/devdocs/release/2.5.5-notes.html) · [CPU wheels](https://pypi.org/project/onnxruntime/1.24.2/#files) · [CUDA wheels](https://pypi.org/project/onnxruntime-gpu/1.24.1/#files) · [OpenCV package guidance](https://pypi.org/project/opencv-python/4.11.0.86/) · [PyYAML wheels](https://pypi.org/project/PyYAML/6.0.3/#files)

## Alternatives

- Use one newer NumPy and ONNX Runtime stack across the full range. That would
  also change the established Python 3.12 stack and require broader regression
  testing of existing scans.
- Install the missing GUI library in the gateway image. Headless OpenCV avoids
  that operating-system dependency and gives `cv2` a single package owner.

## Consequences and validation boundary

The checkout defaults to Python 3.12. Apple Silicon uses the dedicated d1 MLX
runtime from [ADR 0105](0105-8-bit-mlx-d1-on-apple-silicon.md). The local detector
extra's pinned torchvision excludes Python 3.14.1. On macOS, the CPU ONNX Runtime
wheel for Python 3.14 requires Apple Silicon and macOS 14 or later. Use 3.12 or
3.13 for the OCR extra on Intel Macs.
[torchvision metadata](https://pypi.org/project/torchvision/0.29.2/) · [CPU wheels](https://pypi.org/project/onnxruntime/1.24.2/#files)

The compatibility trial ran the existing tests on macOS ARM64 under Python
3.12.2, 3.13.12 and 3.14.6. A local CPU scan of one benign image with PP-OCRv6,
d1 review and Wolf Defender returned identical text and verdicts across all
three interpreters. With headless OpenCV, the LiteLLM 1.112.0 Linux ARM64 image
ran real OCR on the same image. Dataset-wide accuracy, Windows execution,
CUDA and MLX inference, and a LiteLLM guardrail await validation.
