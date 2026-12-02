from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.models.enums import DocumentCategory, DocumentStatus, JobStatus
from app.schemas.common import ORMModel


class ExtractedFieldOut(ORMModel):
    id: int
    field_name: str
    value: str
    page: int
    bbox: dict
    text: str
    confidence: float
    extractor: str
    extraction_version: str


class JobOut(ORMModel):
    id: int
    document_id: int
    status: JobStatus
    stage: str | None
    attempts: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None


class DocumentOut(ORMModel):
    id: int
    application_id: int
    category: DocumentCategory
    detected_category: str | None
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    page_count: int | None
    status: DocumentStatus
    has_text_layer: bool | None
    ocr_confidence: float | None
    created_at: datetime


class DocumentDetail(DocumentOut):
    extracted_fields: list[ExtractedFieldOut] = []
    job: JobOut | None = None
    pdf_metadata: dict | None = None


class ExtractionSummary(BaseModel):
    document_id: int
    status: DocumentStatus
    detected_category: str | None
    page_count: int | None
    has_text_layer: bool | None
    ocr_confidence: float | None
    fields: list[ExtractedFieldOut]
    job: JobOut | None


class UploadResponse(BaseModel):
    document: DocumentOut
    idempotent_replay: bool = False
