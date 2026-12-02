from __future__ import annotations

"""Bridge between the API layer and the document AI package.

Only this module (in the API layer) is allowed to know about both sides. The
document_ai / validation / compliance packages never import app.*.
"""

import json
import logging
import time
from datetime import UTC, datetime

from sqlalchemy import select

from app.database import SessionLocal
from app.models.document import Document, ExtractedField
from app.models.enums import DocumentStatus, JobStatus
from app.models.job import DocumentProcessingJob

logger = logging.getLogger("veriai.pipeline")


def process_document_job(job_id: int) -> None:
    from document_ai.pipeline import process_document

    with SessionLocal() as db:
        job = db.get(DocumentProcessingJob, job_id)
        if job is None:
            return
        document = db.get(Document, job.document_id)
        if document is None:
            job.status = JobStatus.FAILED
            job.error = "Document row disappeared before processing"
            db.commit()
            return
        job.stage = "loading"
        document.status = DocumentStatus.PROCESSING
        db.commit()
        document_id = document.id
        stored_path = document.stored_path
        mime_type = document.mime_type
        declared_category = document.category.value

    started = time.perf_counter()
    result = process_document(stored_path, mime_type=mime_type, declared_category=declared_category)
    elapsed_ms = int((time.perf_counter() - started) * 1000)

    with SessionLocal() as db:
        job = db.get(DocumentProcessingJob, job_id)
        document = db.get(Document, document_id)
        if job is None or document is None:
            return

        if result.error:
            job.status = JobStatus.FAILED
            job.error = result.error[:2000]
            job.stage = "failed"
            job.finished_at = datetime.now(UTC)
            job.duration_ms = elapsed_ms
            document.status = DocumentStatus.FAILED
            db.commit()
            return

        db.query(ExtractedField).filter(ExtractedField.document_id == document.id).delete()
        for field in result.fields:
            db.add(
                ExtractedField(
                    document_id=document.id,
                    field_name=field.field_name,
                    value=field.value,
                    page=field.page,
                    bbox=field.bbox,
                    text=field.text,
                    confidence=field.confidence,
                    extractor=field.extractor,
                    extraction_version=field.extraction_version,
                )
            )
        document.page_count = result.page_count
        document.has_text_layer = result.has_text_layer
        document.ocr_confidence = result.ocr_confidence
        document.detected_category = result.detected_category
        document.phash = result.phash
        document.pdf_metadata = result.pdf_metadata
        document.status = DocumentStatus.PROCESSED

        job.status = JobStatus.DONE
        job.stage = "done"
        job.finished_at = datetime.now(UTC)
        job.duration_ms = elapsed_ms
        job.metrics = json.dumps(
            {
                "pages": result.page_count,
                "ocr_pages": result.ocr_pages,
                "field_count": len(result.fields),
                "classification": {
                    "category": result.detected_category,
                    "confidence": result.classification_confidence,
                },
            }
        )
        db.commit()
    logger.info("Processed document %s in %s ms", document_id, elapsed_ms)


def documents_for_application(db, application_id: int) -> list[Document]:
    return list(
        db.scalars(
            select(Document).where(Document.application_id == application_id).order_by(Document.id)
        ).all()
    )
