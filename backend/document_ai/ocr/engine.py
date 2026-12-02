from __future__ import annotations

import threading

import numpy as np

from document_ai.types import TextLine

_engine = None
_lock = threading.Lock()


def get_engine():
    """Lazily construct the RapidOCR engine (bundled ONNX models, CPU by default)."""
    global _engine
    if _engine is None:
        with _lock:
            if _engine is None:
                try:
                    from rapidocr_onnxruntime import RapidOCR
                except ImportError as exc:  # pragma: no cover
                    raise RuntimeError(
                        "RapidOCR is not installed; scanned documents cannot be processed"
                    ) from exc
                _engine = RapidOCR()
    return _engine


def _box_to_bbox(points, width: int, height: int) -> dict[str, float]:
    xs = [float(point[0]) for point in points]
    ys = [float(point[1]) for point in points]
    return {
        "x0": round(max(0.0, min(xs) / width), 5),
        "y0": round(max(0.0, min(ys) / height), 5),
        "x1": round(min(1.0, max(xs) / width), 5),
        "y1": round(min(1.0, max(ys) / height), 5),
    }


def ocr_image(image: np.ndarray, page: int = 1) -> tuple[list[TextLine], float]:
    """Run OCR on one image. Returns lines and the mean recognition confidence."""
    engine = get_engine()
    height, width = image.shape[:2]
    result, _elapsed = engine(image)
    if not result:
        return [], 0.0
    lines: list[TextLine] = []
    scores: list[float] = []
    for item in result:
        box, text, score = item[0], item[1], float(item[2])
        text = str(text).strip()
        if not text:
            continue
        scores.append(score)
        lines.append(
            TextLine(
                text=text,
                page=page,
                bbox=_box_to_bbox(box, width, height),
                confidence=round(score, 4),
            )
        )
    lines.sort(key=lambda line: (line.bbox["y0"], line.bbox["x0"]))
    return lines, round(sum(scores) / len(scores), 4) if scores else 0.0
