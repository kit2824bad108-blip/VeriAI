from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse
from reporting.pdf_generator import render_report
from reporting.report_builder import build_report_data
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import NotFoundError
from app.core.rbac import ensure_application_access, require_capability
from app.core.storage import report_path
from app.database import get_db
from app.dependencies import get_current_user
from app.models.application import Application
from app.models.finding import ValidationFinding
from app.models.review import ReviewDecision
from app.models.rule import ComplianceResult
from app.models.user import User
from app.schemas.analysis import ReportSummary

router = APIRouter(tags=["reports"])


def _get_application(db: Session, application_id: int, user: User) -> Application:
    application = db.get(Application, application_id)
    if application is None:
        raise NotFoundError("Application not found", code="application_not_found")
    ensure_application_access(user, application)
    return application


def _latest_file(application_id: int) -> Path | None:
    directory = settings.reports_dir / str(application_id)
    latest = directory / "latest.pdf"
    return latest if latest.is_file() else None


def _counts(db: Session, application_id: int) -> tuple[dict[str, int], dict[str, int]]:
    findings = db.scalars(
        select(ValidationFinding).where(ValidationFinding.application_id == application_id)
    ).all()
    finding_counts = {"CRITICAL": 0, "WARNING": 0, "INFO": 0}
    for finding in findings:
        key = finding.severity.value if hasattr(finding.severity, "value") else finding.severity
        finding_counts[key] = finding_counts.get(key, 0) + 1
    results = db.scalars(
        select(ComplianceResult).where(ComplianceResult.application_id == application_id)
    ).all()
    compliance_counts = {"PASS": 0, "FAIL": 0, "NOT_APPLICABLE": 0, "ERROR": 0}
    for result in results:
        key = result.status.value if hasattr(result.status, "value") else result.status
        compliance_counts[key] = compliance_counts.get(key, 0) + 1
    return finding_counts, compliance_counts


@router.post("/reports/{application_id}/generate", response_model=ReportSummary)
def generate_report(
    application_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ReportSummary:
    require_capability(user, "reports:generate")
    application = _get_application(db, application_id, user)
    if not application.documents:
        raise NotFoundError("Application has no documents to report on", code="no_documents")

    data = build_report_data(db, application, generated_by=f"{user.full_name} ({user.role.value})")
    timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    target = report_path(application.id, f"verification-report-{timestamp}.pdf")
    render_report(data, target)

    latest = report_path(application.id, "latest.pdf")
    latest.write_bytes(target.read_bytes())
    digest = hashlib.sha256(latest.read_bytes()).hexdigest()

    request.state.audit_application_id = application.id
    request.state.audit_entity_id = application.id

    finding_counts, compliance_counts = _counts(db, application.id)
    latest_review = db.scalar(
        select(ReviewDecision)
        .where(ReviewDecision.application_id == application.id)
        .order_by(ReviewDecision.created_at.desc(), ReviewDecision.id.desc())
        .limit(1)
    )
    return ReportSummary(
        application_id=application.id,
        report_available=True,
        generated_at=datetime.now(UTC),
        sha256=digest,
        finding_counts=finding_counts,
        compliance_counts=compliance_counts,
        latest_decision=latest_review.decision.value if latest_review else None,
        download_path=f"/api/v1/reports/{application.id}/file",
    )


@router.get("/reports/{application_id}", response_model=ReportSummary)
def get_report_summary(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ReportSummary:
    require_capability(user, "reports:read")
    application = _get_application(db, application_id, user)
    latest = _latest_file(application.id)
    finding_counts, compliance_counts = _counts(db, application.id)
    latest_review = db.scalar(
        select(ReviewDecision)
        .where(ReviewDecision.application_id == application.id)
        .order_by(ReviewDecision.created_at.desc(), ReviewDecision.id.desc())
        .limit(1)
    )
    return ReportSummary(
        application_id=application.id,
        report_available=latest is not None,
        generated_at=(
            datetime.fromtimestamp(latest.stat().st_mtime, tz=UTC) if latest else None
        ),
        sha256=hashlib.sha256(latest.read_bytes()).hexdigest() if latest else None,
        finding_counts=finding_counts,
        compliance_counts=compliance_counts,
        latest_decision=latest_review.decision.value if latest_review else None,
        download_path=f"/api/v1/reports/{application.id}/file",
    )


@router.get("/reports/{application_id}/file")
def download_report(
    application_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> FileResponse:
    require_capability(user, "reports:read")
    application = _get_application(db, application_id, user)
    latest = _latest_file(application.id)
    if latest is None:
        raise NotFoundError("No report has been generated for this application", code="report_missing")
    return FileResponse(
        latest,
        media_type="application/pdf",
        filename=f"veriai-application-{application.id}.pdf",
        headers={"Cache-Control": "no-store"},
    )
