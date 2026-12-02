from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.analysis import documents_ready, run_compliance_for_application
from app.core.errors import ConflictError, NotFoundError
from app.core.rbac import ensure_application_access, require_capability
from app.database import get_db
from app.dependencies import get_current_user
from app.models.application import Application
from app.models.finding import EvidenceRecord, ValidationFinding
from app.models.rule import ComplianceResult
from app.models.user import User
from app.schemas.analysis import (
    ComplianceResultOut,
    ComplianceSummary,
    serialize_evidence,
)

router = APIRouter(tags=["compliance"])


def _get_application(db: Session, application_id: int, user: User) -> Application:
    application = db.get(Application, application_id)
    if application is None:
        raise NotFoundError("Application not found", code="application_not_found")
    ensure_application_access(user, application)
    return application


def _summary(db: Session, application: Application) -> ComplianceSummary:
    results = db.scalars(
        select(ComplianceResult)
        .where(ComplianceResult.application_id == application.id)
        .order_by(ComplianceResult.rule_key)
    ).all()
    counts = {"PASS": 0, "FAIL": 0, "NOT_APPLICABLE": 0, "ERROR": 0}
    items: list[ComplianceResultOut] = []
    for result in results:
        status = result.status.value if hasattr(result.status, "value") else result.status
        counts[status] = counts.get(status, 0) + 1
        spec = result.rule_version.spec if result.rule_version else {}
        evidence_rows = db.scalars(
            select(EvidenceRecord).where(
                EvidenceRecord.finding_id.in_(
                    select(ValidationFinding.id).where(
                        ValidationFinding.application_id == application.id,
                        ValidationFinding.rule_id == result.rule_key,
                    )
                )
            )
        ).all()
        items.append(
            ComplianceResultOut(
                id=result.id,
                rule_key=result.rule_key,
                rule_title=(spec or {}).get("title"),
                rule_version=result.rule_version.version if result.rule_version else "",
                status=status,
                severity=(spec or {}).get("severity"),
                message=result.message,
                evaluated_at=result.evaluated_at,
                details=result.details,
                evidence=[serialize_evidence(row) for row in evidence_rows],
            )
        )
    evaluated_at = max((result.evaluated_at for result in results), default=None)
    return ComplianceSummary(
        application_id=application.id,
        rules_evaluated=len(results),
        counts=counts,
        results=items,
        evaluated_at=evaluated_at,
    )


@router.post("/compliance/{application_id}", response_model=ComplianceSummary)
def run_compliance_endpoint(
    application_id: int,
    request: Request,
    on_date: date | None = Query(None, description="Evaluate as of this date (default: today)"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ComplianceSummary:
    require_capability(user, "compliance:run")
    application = _get_application(db, application_id, user)
    if not application.documents:
        raise ConflictError("Upload documents before running compliance", code="no_documents")
    ready, pending = documents_ready(db, application.id)
    if not ready:
        raise ConflictError(
            f"{pending} document(s) are still processing; try again shortly",
            code="documents_processing",
            details={"pending": pending},
        )
    run_compliance_for_application(db, application, on_date=on_date)
    request.state.audit_application_id = application.id
    return _summary(db, application)


@router.get("/compliance/{application_id}", response_model=ComplianceSummary)
def get_compliance(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ComplianceSummary:
    require_capability(user, "documents:read")
    application = _get_application(db, application_id, user)
    return _summary(db, application)
