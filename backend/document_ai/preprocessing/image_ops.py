from __future__ import annotations

import io
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from PIL import Image


def render_pdf_page(path: str | Path, page_number: int, dpi: int = 300) -> np.ndarray:
    """Render a PDF page to a BGR numpy image at the requested DPI."""
    with pymupdf.open(path) as document:
        page = document.load_page(page_number)
        pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
        image = np.frombuffer(pixmap.samples, dtype=np.uint8)
        image = image.reshape(pixmap.height, pixmap.width, 3)
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR).copy()


def load_image(path: str | Path) -> np.ndarray:
    """Read an image without cv2.imread so non-ASCII Windows paths work."""
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Cannot decode image: {Path(path).name}")
    return image


def _deskew(gray: np.ndarray) -> np.ndarray:
    inverted = cv2.bitwise_not(gray)
    _, threshold = cv2.threshold(inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)
    coords = cv2.findNonZero(threshold)
    if coords is None:
        return gray
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = 90 + angle
    if abs(angle) < 0.3 or abs(angle) > 15:
        return gray
    height, width = gray.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(
        gray, matrix, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )


MAX_OCR_DIMENSION = 2000


def preprocess_for_ocr(image: np.ndarray) -> np.ndarray:
    """Grayscale, normalize resolution, deskew and denoise for OCR.

    Resolution is capped before any filtering: bounding boxes are normalized, so
    a bounded working image keeps geometry usable while making OCR cost predictable
    (a 300 DPI A4 page is otherwise ~10k pixels tall).
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    height, width = gray.shape[:2]
    longest = max(height, width)
    if longest > MAX_OCR_DIMENSION:
        scale = MAX_OCR_DIMENSION / longest
        gray = cv2.resize(
            gray, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_AREA
        )
    elif longest < 1200:
        scale = 1200 / longest
        gray = cv2.resize(
            gray, (int(width * scale), int(height * scale)), interpolation=cv2.INTER_CUBIC
        )
    gray = _deskew(gray)
    # A 3x3 median removes speckle cheaply; non-local means is far too slow at this size.
    gray = cv2.medianBlur(gray, 3)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def perceptual_hash(image: np.ndarray) -> str:
    import imagehash

    if image.ndim == 3:
        image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
    return str(imagehash.phash(Image.fromarray(image)))


def to_png_bytes(image: np.ndarray) -> bytes:
    success, buffer = cv2.imencode(".png", image)
    if not success:  # pragma: no cover
        raise ValueError("Failed to encode image")
    return io.BytesIO(buffer.tobytes()).getvalue()
