"""Find text lines in a background image and read the selected lines on demand.

The editor uses PP-OCRv6 tiny's detector when an image is added. Detection runs
on one thread and takes a few hundred milliseconds per image on a laptop CPU
(ADR 0093). Line positions are cached per image. Copy uses the same engine to
orient and recognize only the selected lines.
"""

import hashlib
from io import BytesIO
import threading

import numpy as np
from PIL import Image, UnidentifiedImageError

MODEL = "ppocr-v6-tiny"
SETUP_HINT = "Run `vipi setup --ocr-mode speed` to find text in background images."

_lock = threading.Lock()  # keep detection and recognition on one thread
_engine = None
_cache = {}  # image SHA-256 -> list of line polygons


class Unavailable(RuntimeError):
    """The tiny OCR model or the OCR runtime is not installed."""


def _ocr():
    global _engine
    if _engine is None:
        from vipi.config import cache_directory
        from vipi.ocr.engines import RapidEngine

        try:
            _engine = RapidEngine(MODEL, cache_directory() / "ocr", threads=1)
        except (ValueError, FileNotFoundError, ImportError) as error:
            raise Unavailable(f"{error} {SETUP_HINT}") from None
    return _engine.ocr


def _detector():
    return _ocr().text_det


def _image_pixels(image_png):
    try:
        with Image.open(BytesIO(image_png)) as image:
            return np.ascontiguousarray(np.asarray(image.convert("RGB"))[:, :, ::-1])
    except (UnidentifiedImageError, OSError):
        raise ValueError("The image could not be decoded.") from None


def find_lines(image_png):
    """Text line polygons [[[x, y], …4 corners], …] in image pixels."""
    key = hashlib.sha256(image_png).hexdigest()
    if key in _cache:
        return _cache[key]
    pixels = _image_pixels(image_png)
    with _lock:
        result = _detector()(pixels)
    boxes = getattr(result, "boxes", None)
    lines = (
        []
        if boxes is None
        else [
            [[round(float(x), 1), round(float(y), 1)] for x, y in box] for box in boxes
        ]
    )
    _cache[key] = lines
    return lines


def read_lines(image_png, indices):
    """Recognize selected polygons in the detector's reading order."""
    if (
        not isinstance(indices, list)
        or not indices
        or any(type(index) is not int or index < 0 for index in indices)
    ):
        raise ValueError("Select one or more text lines.")

    lines = find_lines(image_png)
    if max(indices) >= len(lines):
        raise ValueError("A selected text line was not found in this image.")
    boxes = np.asarray(
        [lines[index] for index in sorted(set(indices))], dtype=np.float32
    )
    pixels = _image_pixels(image_png)
    with _lock:
        ocr = _ocr()
        from rapidocr.ch_ppocr_rec.typings import TextRecInput

        crops = ocr.crop_text_regions(pixels, boxes)
        crops, _ = ocr.cls_and_rotate(crops)
        result = ocr.text_rec(TextRecInput(img=crops))
    return "\n".join(result.txts or ())
