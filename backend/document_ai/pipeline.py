from __future__ import annotations

import logging
from pathlib import Path

import pymupdf

from document_ai.classification.classifier import classify
from document_ai.extraction.extractors import extract_fields
from document_ai.ocr.engine import ocr_image
from document_ai.pdf_text import extract_text_layer
from document_ai.preprocessing.image_ops import (
    load_image,
    perceptual_hash,
    preprocess_for_ocr,
    render_pdf_page,
)
from document_ai.types import DocumentResult, TextLine

logger = logging.getLogger("veriai.document_ai")

MIN_CHARS_PER_PAGE = 40


def _scan_pdf(path: str, page_count: int) -> tuple[list[TextLine], float, int]:
    lines: list[TextLine] = []
    confidences: list[float] = []
    for page_index in range(page_count):
        image = render_pdf_page(path, page_index, dpi=300)
        processed = preprocess_for_ocr(image)
        page_lines, confidence = ocr_image(processed, page=page_index + 1)
        lines.extend(page_lines)
        confidences.append(confidence)
    mean_confidence = round(sum(confidences) / len(confidences), 4) if confidences else 0.0
    return lines, mean_confidence, page_count


def process_document(
    path: str | Path,
    *,
    mime_type: str = "application/pdf",
    declared_category: str | None = None,
) -> DocumentResult:
    """Run the full local pipeline on one stored document.

    Never raises for expected document problems: unreadable inputs come back as a
    DocumentResult with `error` set so the job can be marked FAILED with a reason.
    """
    path = str(path)
    try:
        if mime_type.startswith("image/"):
            return _process_image(path)
        return _process_pdf(path)
    except Exception as exc:  # pragma: no cover - defensive boundary
        logger.exception("Document pipeline failed for %s", Path(path).name)
        return DocumentResult(
            page_count=0,
            has_text_layer=False,
            ocr_confidence=None,
            ocr_pages=0,
            error=f"{type(exc).__name__}: {exc}",
        )


def _finish(result: DocumentResult, lines: list[TextLine], text: str) -> DocumentResult:
    category, confidence, scores = classify(text, lines)
    result.detected_category = category
    result.classification_confidence = confidence
    result.classification_scores = scores
    result.fields = extract_fields(lines)
    result.text = text
    return result


def _process_pdf(path: str) -> DocumentResult:
    try:
        lines, metadata, page_count = extract_text_layer(path)
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        return DocumentResult(
            page_count=0,
            has_text_layer=False,
            ocr_confidence=None,
            ocr_pages=0,
            error=f"Unreadable PDF: {exc}",
        )

    text = "\n".join(line.text for line in lines)
    has_text_layer = len(text.strip()) >= MIN_CHARS_PER_PAGE * max(1, page_count)

    with pymupdf.open(path) as document:
        first_page = document.load_page(0) if document.page_count else None
        phash = None
        if first_page is not None:
            pixmap = first_page.get_pixmap(dpi=100, colorspace=pymupdf.csRGB, alpha=False)
            import numpy as np

            image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                pixmap.height, pixmap.width, 3
            )
            phash = perceptual_hash(image[:, :, ::-1])

    if has_text_layer:
        result = DocumentResult(
            page_count=page_count,
            has_text_layer=True,
            ocr_confidence=None,
            ocr_pages=0,
            pdf_metadata=metadata,
            phash=phash,
        )
        return _finish(result, lines, text)

    ocr_lines, ocr_confidence, ocr_pages = _scan_pdf(path, page_count)
    ocr_text = "\n".join(line.text for line in ocr_lines)
    result = DocumentResult(
        page_count=page_count,
        has_text_layer=False,
        ocr_confidence=ocr_confidence,
        ocr_pages=ocr_pages,
        pdf_metadata=metadata,
        phash=phash,
    )
    return _finish(result, ocr_lines, ocr_text)


def _process_image(path: str) -> DocumentResult:
    image = load_image(path)
    processed = preprocess_for_ocr(image)
    lines, confidence = ocr_image(processed, page=1)
    text = "\n".join(line.text for line in lines)
    result = DocumentResult(
        page_count=1,
        has_text_layer=False,
        ocr_confidence=confidence,
        ocr_pages=1,
        pdf_metadata={"format": "image"},
        phash=perceptual_hash(image),
    )
    return _finish(result, lines, text)
