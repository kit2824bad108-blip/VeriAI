from __future__ import annotations

from datetime import UTC, datetime

from app.models.application import Application
from app.models.audit import AuditLog
from app.models.finding import ValidationFinding
from app.models.review import ReviewDecision
from app.models.rule import ComplianceResult
from sqlalchemy import select
from sqlalchemy.orm import Session

NOTICES = [
    "This report is preliminary decision support. Final decisions are made only by authorized human officers.",
    "VeriAI is not integrated with AICTE or any regulator. Compliance rules are configurable JSON "
    "representations awaiting authorized access to official norms.",
    "QR codes are recorded as claims requiring issuer confirmation; they are never treated as proof "
    "of authenticity.",
    "Digital-signature verification is not implemented for formats this stack cannot verify offline; "
    "the absence of a verifiable signature is reported rather than assumed.",
]


def build_report_data(db: Session, application: Application, *, generated_by: str) -> dict:
    findings = db.scalars(
        select(ValidationFinding)
        .where(ValidationFinding.application_id == application.id)
        .order_by(ValidationFinding.severity, ValidationFinding.id)
    ).all()
    results = db.scalars(
        select(ComplianceResult)
        .where(ComplianceResult.application_id == application.id)
        .order_by(ComplianceResult.rule_key)
    ).all()
    latest_review = db.scalar(
        select(ReviewDecision)
        .where(ReviewDecision.application_id == application.id)
        .order_by(ReviewDecision.created_at.desc(), ReviewDecision.id.desc())
        .limit(1)
    )
    audit_rows = db.scalars(
        select(AuditLog)
        .where(AuditLog.application_id == application.id)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(100)
    ).all()

    severity_counts = {"CRITICAL": 0, "WARNING": 0, "INFO": 0}
    for finding in findings:
        key = finding.severity.value if hasattr(finding.severity, "value") else finding.severity
        severity_counts[key] = severity_counts.get(key, 0) + 1
    compliance_counts = {"PASS": 0, "FAIL": 0, "NOT_APPLICABLE": 0, "ERROR": 0}
    for result in results:
        key = result.status.value if hasattr(result.status, "value") else result.status
        compliance_counts[key] = compliance_counts.get(key, 0) + 1

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "generated_by": generated_by,
        "notices": NOTICES,
        "application": {
            "id": application.id,
            "application_type": application.application_type,
            "academic_year": application.academic_year,
            "status": application.status.value,
            "submitted_at": application.submitted_at.isoformat() if application.submitted_at else None,
            "created_at": application.created_at.isoformat() if application.created_at else None,
        },
        "institution": {
            "name": application.institution.name if application.institution else "",
            "code": application.institution.code if application.institution else "",
            "city": application.institution.city if application.institution else "",
            "state": application.institution.state if application.institution else "",
        },
        "severity_counts": severity_counts,
        "compliance_counts": compliance_counts,
        "findings": [
            {
                "id": finding.id,
                "check_id": finding.check_id,
                "title": finding.title,
                "description": finding.description,
                "severity": finding.severity.value,
                "source": finding.source.value,
                "rule_id": finding.rule_id,
                "rule_version": finding.rule_version,
                "model_confidence": finding.model_confidence,
                "evidence": [
                    {
                        "document_id": evidence.document_id,
                        "page": evidence.page,
                        "bbox": evidence.bbox,
                        "extracted_text": evidence.extracted_text,
                        "source": evidence.source.value,
                        "confidence": evidence.confidence,
                    }
                    for evidence in sorted(finding.evidence, key=lambda item: item.id)
                ],
            }
            for finding in findings
        ],
        "compliance": [
            {
                "rule_key": result.rule_key,
                "rule_version": result.rule_version.version if result.rule_version else "",
                "title": (result.rule_version.spec or {}).get("title") if result.rule_version else "",
                "status": result.status.value,
                "message": result.message,
                "severity": (result.details or {}).get("severity"),
            }
            for result in results
        ],
        "review": (
            {
                "decision": latest_review.decision.value,
                "comments": latest_review.comments,
                "officer_id": latest_review.officer_id,
                "designation": latest_review.officer_designation,
                "recorded_at": latest_review.created_at.isoformat(),
            }
            if latest_review
            else None
        ),
        "audit_trail": [
            {
                "action": row.action,
                "actor_id": row.user_id,
                "status_code": row.status_code,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
            for row in audit_rows
        ],
    }
