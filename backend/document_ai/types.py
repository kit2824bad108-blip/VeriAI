from __future__ import annotations

from dataclasses import dataclass, field

EXTRACTION_VERSION = "1.0.0"


@dataclass
class TextLine:
    """One visual line of text with page-normalized bounding box."""

    text: str
    page: int
    bbox: dict[str, float]
    confidence: float = 1.0


@dataclass
class FieldCandidate:
    field_name: str
    value: str
    page: int
    bbox: dict[str, float]
    text: str
    confidence: float
    extractor: str
    extraction_version: str = EXTRACTION_VERSION


@dataclass
class DocumentResult:
    page_count: int
    has_text_layer: bool
    ocr_confidence: float | None
    ocr_pages: int
    fields: list[FieldCandidate] = field(default_factory=list)
    text: str = ""
    detected_category: str | None = None
    classification_confidence: float = 0.0
    classification_scores: dict[str, float] = field(default_factory=dict)
    pdf_metadata: dict | None = None
    phash: str | None = None
    error: str | None = None
