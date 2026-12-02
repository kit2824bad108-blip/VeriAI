from __future__ import annotations

import logging
from pathlib import Path

import pymupdf
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import (
    ConflictError,
    NotFoundError,
    UnsupportedMediaTypeError,
    ValidationError,
)
from app.core.rbac import (
    ensure_application_access,
    ensure_application_editable,
    require_capability,
)
from app.core.storage import (
    remove_tree,
    safe_filename,
    sniff_mime,
    upload_path,
    write_stream,
)
from app.database import get_db
from app.dependencies import get_current_user
from app.models.application import Application
from app.models.document import Document
from app.models.enums import DocumentCategory, DocumentStatus, JobStatus
from app.models.job import DocumentProcessingJob
from app.models.user import User
from app.schemas.analysis import VerificationOut
from app.schemas.common import MessageOut, Page
from app.schemas.document import (
    DocumentDetail,
    DocumentOut,
    ExtractionSummary,
    JobOut,
    UploadResponse,
)

logger = logging.getLogger("veriai.documents")
router = APIRouter(tags=["documents"])


@router.post(
    "/documents/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    request: Request,
    application_id: int = Form(...),
    category: DocumentCategory = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> UploadResponse:
    require_capability(user, "documents:upload")
    application = db.get(Application, application_id)
    if application is None:
        raise NotFoundError("Application not found", code="application_not_found")
    ensure_application_access(user, application)
    ensure_application_editable(application)

    head = await file.read(16)
    sniffed = sniff_mime(head)
    if sniffed is None or sniffed[0] not in settings.allowed_mime_list:
        raise UnsupportedMediaTypeError(
            "Only PDF, PNG and JPEG documents are accepted", code="unsupported_file_type"
        )
    mime_type, extension = sniffed
    await file.seek(0)

    document = Document(
        application_id=application.id,
        category=category,
        original_filename=safe_filename(file.filename or f"document{extension}"),
        stored_path="",
        mime_type=mime_type,
        size_bytes=0,
        sha256="",
        status=DocumentStatus.UPLOADED,
        uploaded_by=user.id,
    )
    db.add(document)
    db.flush()

    destination = upload_path(application.id, document.id, extension)
    try:
        size, digest = write_stream(
            file.file, destination, max_bytes=settings.max_upload_mb * 1024 * 1024
        )
    except Exception:
        db.rollback()
        raise
    finally:
        await file.close()

    # Upload idempotency: an identical byte stream already in this application is a replay.
    existing = db.scalar(
        select(Document).where(
            Document.application_id == application.id,
            Document.sha256 == digest,
            Document.id != document.id,
        )
    )
    if existing is not None:
        db.rollback()
        remove_tree(destination.parent)
        return UploadResponse(
            document=DocumentOut.model_validate(existing),
            idempotent_replay=True,
        )

    document.stored_path = str(destination)
    document.size_bytes = size
    document.sha256 = digest
    job = DocumentProcessingJob(document_id=document.id, status=JobStatus.QUEUED)
    db.add(job)
    db.commit()
    db.refresh(document)
    request.state.audit_application_id = application.id
    request.state.audit_entity_id = document.id

    from app.core.jobs import enqueue_or_process

    enqueue_or_process(document.id)
    # In synchronous mode the job has already finished; return the current state.
    db.refresh(document)
    return UploadResponse(document=DocumentOut.model_validate(document))


@router.get("/documents", response_model=Page[DocumentOut])
def list_documents(
    application_id: int = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Page[DocumentOut]:
    require_capability(user, "documents:read")
    application = db.get(Application, application_id)
    if application is None:
        raise NotFoundError("Application not found", code="application_not_found")
    ensure_application_access(user, application)
    total = (
        db.scalar(
            select(func.count()).select_from(Document).where(Document.application_id == application.id)
        )
        or 0
    )
    rows = db.scalars(
        select(Document)
        .where(Document.application_id == application.id)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page[DocumentOut](
        items=[DocumentOut.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


def _document_for(db: Session, document_id: int, user: User, capability: str) -> tuple[Document, Application]:
    require_capability(user, capability)
    document = db.get(Document, document_id)
    if document is None:
        raise NotFoundError("Document not found", code="document_not_found")
    application = db.get(Application, document.application_id)
    if application is None:  # pragma: no cover - FK guarantees this
        raise NotFoundError("Application not found", code="application_not_found")
    ensure_application_access(user, application)
    return document, application


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DocumentDetail:
    document, _ = _document_for(db, document_id, user, "documents:read")
    detail = DocumentDetail.model_validate(document)
    job = db.scalar(
        select(DocumentProcessingJob)
        .where(DocumentProcessingJob.document_id == document.id)
        .order_by(DocumentProcessingJob.id.desc())
        .limit(1)
    )
    detail.job = JobOut.model_validate(job) if job else None
    return detail


@router.get("/documents/{document_id}/file")
def download_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    document, _ = _document_for(db, document_id, user, "documents:read")
    path = Path(document.stored_path)
    if not path.is_file():
        raise NotFoundError("Stored file is missing", code="file_missing")
    return FileResponse(
        path,
        media_type=document.mime_type,
        filename=document.original_filename,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("/documents/{document_id}/pages/{page_number}.png")
def render_page(
    document_id: int,
    page_number: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """Render one page for the evidence viewer. Coordinates are normalized, so a
    fixed-width render keeps bounding boxes aligned."""
    document, _ = _document_for(db, document_id, user, "documents:read")
    path = Path(document.stored_path)
    if not path.is_file():
        raise NotFoundError("Stored file is missing", code="file_missing")
    if document.mime_type.startswith("image/"):
        data = path.read_bytes()
        return Response(content=data, media_type=document.mime_type, headers={"Cache-Control": "private, max-age=300"})
    try:
        with pymupdf.open(path) as pdf:
            if page_number < 1 or page_number > pdf.page_count:
                raise ValidationError("Page number out of range", code="page_out_of_range")
            pixmap = pdf.load_page(page_number - 1).get_pixmap(dpi=110)
            return Response(
                content=pixmap.tobytes("png"),
                media_type="image/png",
                headers={"Cache-Control": "private, max-age=300"},
            )
    except pymupdf.FileDataError as exc:
        raise ValidationError("Document cannot be rendered", code="unreadable_document") from exc


@router.get("/documents/{document_id}/verification", response_model=VerificationOut)
def verify_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> VerificationOut:
    """Report QR and signature evidence without making authenticity claims."""
    from explainability.verification.qr_verifier import decode_qr, qr_status
    from explainability.verification.signature_verifier import signature_status

    document, _ = _document_for(db, document_id, user, "documents:read")
    path = Path(document.stored_path)
    if not path.is_file():
        raise NotFoundError("Stored file is missing", code="file_missing")
    is_image = document.mime_type.startswith("image/")
    payloads = decode_qr(path, is_image=is_image)
    status, notice = qr_status(payloads)
    signature, signature_notice = signature_status(path)
    return VerificationOut(
        document_id=document.id,
        qr_payloads=payloads,
        qr_registry_status=status,
        qr_notice=notice,
        signature_status=signature,
        signature_notice=signature_notice,
    )


@router.delete("/documents/{document_id}", response_model=MessageOut)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> MessageOut:
    document, application = _document_for(db, document_id, user, "documents:delete")
    ensure_application_editable(application)
    storage_dir = Path(document.stored_path).parent if document.stored_path else None
    db.delete(document)
    try:
        db.commit()
    except IntegrityError as exc:  # pragma: no cover
        db.rollback()
        raise ConflictError("Document is referenced by an evidence record", code="document_in_use") from exc
    if storage_dir is not None:
        remove_tree(storage_dir)
    return MessageOut(message="Document deleted")


@router.post("/extraction/{document_id}", response_model=JobOut, status_code=202)
def run_extraction(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JobOut:
    """Queue (or run inline) another processing pass for one document."""
    require_capability(user, "extraction:run")
    document, application = _document_for(db, document_id, user, "documents:read")
    ensure_application_editable(application)
    document.status = DocumentStatus.UPLOADED
    job = DocumentProcessingJob(document_id=document.id, status=JobStatus.QUEUED)
    db.add(job)
    db.commit()
    db.refresh(job)
    request.state.audit_application_id = application.id
    request.state.audit_entity_id = document.id

    from app.core.jobs import enqueue_or_process

    enqueue_or_process(document.id)
    db.refresh(job)
    return JobOut.model_validate(job)


@router.get("/extraction/{document_id}", response_model=ExtractionSummary)
def get_extraction(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ExtractionSummary:
    document, _ = _document_for(db, document_id, user, "documents:read")
    job = db.scalar(
        select(DocumentProcessingJob)
        .where(DocumentProcessingJob.document_id == document.id)
        .order_by(DocumentProcessingJob.id.desc())
        .limit(1)
    )
    summary = ExtractionSummary(
        document_id=document.id,
        status=document.status,
        detected_category=document.detected_category,
        page_count=document.page_count,
        has_text_layer=document.has_text_layer,
        ocr_confidence=document.ocr_confidence,
        fields=[],
        job=JobOut.model_validate(job) if job else None,
    )
    from app.schemas.document import ExtractedFieldOut

    summary.fields = [
        ExtractedFieldOut.model_validate(field)
        for field in sorted(document.extracted_fields, key=lambda f: (f.page, f.id))
    ]
    return summary
