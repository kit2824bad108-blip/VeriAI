from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.analysis import documents_ready, run_validation_for_application
from app.core.errors import ConflictError, NotFoundError
from app.core.rbac import ensure_application_access, require_capability
from app.database import get_db
from app.dependencies import get_current_user
from app.models.application import Application
from app.models.finding import ValidationFinding
from app.models.user import User
from app.schemas.analysis import (
    FindingOut,
    ValidationSummary,
    recommended_action,
    serialize_evidence,
)

router = APIRouter(tags=["validation"])


def serialize_finding(finding: ValidationFinding) -> FindingOut:
    out = FindingOut.model_validate(finding)
    out.evidence = [
        serialize_evidence(evidence) for evidence in sorted(finding.evidence, key=lambda item: item.id)
    ]
    out.source = finding.source.value if hasattr(finding.source, "value") else finding.source
    out.severity = (
        finding.severity.value if hasattr(finding.severity, "value") else finding.severity
    )
    out.recommended_action = recommended_action(finding.check_id)
    return out


def _get_application(db: Session, application_id: int, user: User) -> Application:
    application = db.get(Application, application_id)
    if application is None:
        raise NotFoundError("Application not found", code="application_not_found")
    ensure_application_access(user, application)
    return application


def _summary(db: Session, application: Application) -> ValidationSummary:
    findings = db.scalars(
        select(ValidationFinding)
        .where(ValidationFinding.application_id == application.id)
        .order_by(ValidationFinding.severity, ValidationFinding.id)
    ).all()
    counts = {"CRITICAL": 0, "WARNING": 0, "INFO": 0}
    for finding in findings:
        key = finding.severity.value if hasattr(finding.severity, "value") else finding.severity
        counts[key] = counts.get(key, 0) + 1
    from app.models.document import Document

    total = db.scalar(
        select(func.count()).select_from(Document).where(Document.application_id == application.id)
    ) or 0
    _ready, pending = documents_ready(db, application.id)
    run_at = max(
        (finding.created_at for finding in findings if finding.created_at), default=None
    )
    return ValidationSummary(
        application_id=application.id,
        documents_processed=total - pending,
        documents_pending=pending,
        findings=[serialize_finding(finding) for finding in findings],
        severity_counts=counts,
        run_at=run_at,
    )


@router.post("/validation/{application_id}", response_model=ValidationSummary)
def run_validation_endpoint(
    application_id: int,
    request: Request,
    include_model_checks: bool = Query(True),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ValidationSummary:
    require_capability(user, "validation:run")
    application = _get_application(db, application_id, user)
    if not application.documents:
        raise ConflictError("Upload documents before running validation", code="no_documents")
    ready, pending = documents_ready(db, application.id)
    if not ready:
        raise ConflictError(
            f"{pending} document(s) are still processing; try again shortly",
            code="documents_processing",
            details={"pending": pending},
        )
    run_validation_for_application(db, application, include_model_checks=include_model_checks)
    request.state.audit_application_id = application.id
    return _summary(db, application)


@router.get("/validation/{application_id}", response_model=ValidationSummary)
def get_validation(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ValidationSummary:
    require_capability(user, "documents:read")
    application = _get_application(db, application_id, user)
    return _summary(db, application)
