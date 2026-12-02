from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.rbac import ensure_application_access, require_capability
from app.database import get_db
from app.dependencies import get_current_user
from app.models.application import Application
from app.models.audit import AuditLog
from app.models.job import DocumentProcessingJob
from app.models.user import User
from app.schemas.document import JobOut

router = APIRouter(tags=["audit"])


class AuditLogOut(dict):
    pass


@router.get("/audit/{application_id}")
def list_audit(
    application_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    require_capability(user, "audit:read")
    application = db.get(Application, application_id)
    if application is None:
        raise NotFoundError("Application not found", code="application_not_found")
    ensure_application_access(user, application)

    conditions = [AuditLog.application_id == application_id]
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conditions)) or 0
    rows = db.execute(
        select(AuditLog, User.full_name, User.role)
        .outerjoin(User, AuditLog.user_id == User.id)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        {
            "id": entry.id,
            "action": entry.action,
            "entity_type": entry.entity_type,
            "entity_id": entry.entity_id,
            "status_code": entry.status_code,
            "actor_name": full_name,
            "actor_role": role.value if hasattr(role, "value") else role,
            "ip_address": entry.ip_address,
            "detail": entry.detail,
            "created_at": entry.created_at.isoformat() if entry.created_at else None,
        }
        for entry, full_name, role in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


@router.get("/jobs/{document_id}", response_model=JobOut)
def get_job(
    document_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> JobOut:
    from app.models.document import Document

    document = db.get(Document, document_id)
    if document is None:
        raise NotFoundError("Document not found", code="document_not_found")
    application = db.get(Application, document.application_id)
    if application is None:  # pragma: no cover
        raise NotFoundError("Application not found", code="application_not_found")
    ensure_application_access(user, application)
    job = db.scalar(
        select(DocumentProcessingJob)
        .where(DocumentProcessingJob.document_id == document_id)
        .order_by(DocumentProcessingJob.id.desc())
        .limit(1)
    )
    if job is None:
        raise NotFoundError("No processing job for this document", code="job_not_found")
    return JobOut.model_validate(job)
