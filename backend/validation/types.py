from __future__ import annotations

from dataclasses import dataclass, field

EXTRACTION_SCHEMA_VERSION = "1.0.0"


@dataclass
class EvidencePointer:
    """Where a claim came from. `page=0` is reserved for explicit absence evidence
    (e.g. a required document that is not in the application)."""

    document_id: int | str | None
    page: int
    bbox: dict[str, float] | None
    extracted_text: str
    source: str  # RULE | MODEL | OCR
    confidence: float | None = None
    locator: str | None = None


@dataclass
class EvidenceDocument:
    document_id: int | str
    category: str
    fields: dict[str, str] = field(default_factory=dict)
    field_pointers: dict[str, EvidencePointer] = field(default_factory=dict)
    text: str = ""
    page_count: int = 1
    has_text_layer: bool = True
    ocr_confidence: float | None = None
    sha256: str = ""
    phash: str | None = None
    pdf_metadata: dict | None = None
    detected_category: str | None = None
    stored_path: str | None = None

    def field(self, name: str, default: str | None = None) -> str | None:
        return self.fields.get(name, default)


@dataclass
class EvidenceBundle:
    application_id: int | str
    application_type: str
    academic_year: str
    institution_name: str
    institution_code: str = ""
    documents: list[EvidenceDocument] = field(default_factory=list)

    def by_category(self, category: str) -> list[EvidenceDocument]:
        return [doc for doc in self.documents if doc.category == category]


@dataclass
class FindingDraft:
    check_id: str
    title: str
    description: str
    severity: str  # INFO | WARNING | CRITICAL
    source: str  # RULE | MODEL | OCR
    evidence: list[EvidencePointer] = field(default_factory=list)
    document_id: int | str | None = None
    rule_id: str | None = None
    rule_version: str | None = None
    model_confidence: float | None = None
    details: dict | None = None


@dataclass
class RuleOutcome:
    rule_key: str
    rule_version: str
    status: str  # PASS | FAIL | NOT_APPLICABLE | ERROR
    message: str
    severity: str
    evidence: list[EvidencePointer] = field(default_factory=list)
    details: dict | None = None
