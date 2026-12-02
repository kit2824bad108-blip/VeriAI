from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import ApplicationStatus, DocumentCategory, DocumentStatus
from app.schemas.common import ORMModel

APPLICATION_TYPES = ("EXTENSION_OF_APPROVAL", "NEW_APPROVAL", "RENEWAL")


class ApplicationCreate(BaseModel):
    application_type: str = Field(default="EXTENSION_OF_APPROVAL", max_length=64)
    academic_year: str = Field(min_length=4, max_length=16)
    notes: str | None = Field(default=None, max_length=4000)
    # Only OFFICER/ADMIN may set this; institutions are bound to their own institution.
    institution_id: int | None = None


class ApplicationUpdate(BaseModel):
    application_type: str | None = Field(default=None, max_length=64)
    academic_year: str | None = Field(default=None, min_length=4, max_length=16)
    notes: str | None = Field(default=None, max_length=4000)


class DocumentSummary(ORMModel):
    id: int
    category: DocumentCategory
    original_filename: str
    mime_type: str
    size_bytes: int
    status: DocumentStatus
    page_count: int | None
    created_at: datetime


class SeverityCounts(BaseModel):
    CRITICAL: int = 0
    WARNING: int = 0
    INFO: int = 0


class ApplicationOut(ORMModel):
    id: int
    institution_id: int
    institution_name: str | None = None
    application_type: str
    academic_year: str
    status: ApplicationStatus
    notes: str | None
    submitted_at: datetime | None
    created_at: datetime
    document_count: int = 0
    severity_counts: SeverityCounts = SeverityCounts()


class ApplicationDetail(ApplicationOut):
    documents: list[DocumentSummary] = []
    latest_review: ReviewOut | None = None


class ReviewCreate(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT|NEEDS_INFO)$")
    comments: str = Field(min_length=3, max_length=4000)
    officer_designation: str | None = Field(default=None, max_length=120)


class ReviewOut(ORMModel):
    id: int
    officer_id: int
    decision: str
    comments: str
    officer_designation: str | None
    created_at: datetime


ApplicationDetail.model_rebuild()
