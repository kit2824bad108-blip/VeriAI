from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from compliance.engine import evaluate_rules
from compliance.findings import findings_from_outcomes
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from validation.evidence.guard import ensure_evidence
from validation.types import (
    EvidenceBundle,
    EvidenceDocument,
    EvidencePointer,
    FindingDraft,
    RuleOutcome,
)
from validation.validation_pipeline import run_validation

from app.core.rules_seed import active_rule_specs
from app.models.application import Application
from app.models.document import Document
from app.models.enums import (
    ApplicationStatus,
    ComplianceStatus,
    DocumentStatus,
    FindingSeverity,
    FindingSource,
)
from app.models.finding import EvidenceRecord, ValidationFinding
from app.models.rule import ComplianceResult

logger = logging.getLogger("veriai.analysis")


def documents_ready(db: Session, application_id: int) -> tuple[bool, int]:
    """Return whether all documents are processed, plus the pending count."""
    documents = db.scalars(select(Document).where(Document.application_id == application_id)).all()
    pending = sum(
        1
        for document in documents
        if document.status in (DocumentStatus.UPLOADED, DocumentStatus.PROCESSING)
    )
    return pending == 0, pending


def build_bundle(db: Session, application: Application, institution_name: str) -> EvidenceBundle:
    documents = db.scalars(
        select(Document).where(Document.application_id == application.id).order_by(Document.id)
    ).all()
    evidence_documents: list[EvidenceDocument] = []
    for document in documents:
        fields: dict[str, str] = {}
        pointers: dict[str, EvidencePointer] = {}
        for field in sorted(document.extracted_fields, key=lambda item: item.id):
            fields[field.field_name] = field.value
            pointers[field.field_name] = EvidencePointer(
                document_id=document.id,
                page=field.page,
                bbox=field.bbox,
                extracted_text=field.text,
                source="OCR",
                confidence=field.confidence,
                locator=field.field_name,
            )
        evidence_documents.append(
            EvidenceDocument(
                document_id=document.id,
                category=document.category.value,
                fields=fields,
                field_pointers=pointers,
                text=" \n".join(field.text for field in document.extracted_fields),
                page_count=document.page_count or 1,
                has_text_layer=bool(document.has_text_layer),
                ocr_confidence=document.ocr_confidence,
                sha256=document.sha256,
                phash=document.phash,
                pdf_metadata=document.pdf_metadata,
                detected_category=document.detected_category,
                stored_path=document.stored_path,
            )
        )
    return EvidenceBundle(
        application_id=application.id,
        application_type=application.application_type,
        academic_year=application.academic_year,
        institution_name=institution_name,
        institution_code=application.institution.code if application.institution else "",
        documents=evidence_documents,
    )


def _severity(value: str) -> FindingSeverity:
    try:
        return FindingSeverity(value)
    except ValueError:
        return FindingSeverity.WARNING


def _source(value: str) -> FindingSource:
    try:
        return FindingSource(value)
    except ValueError:
        return FindingSource.RULE


def persist_findings(
    db: Session,
    application: Application,
    drafts: list[FindingDraft],
    *,
    replace_sources: tuple[FindingSource, ...],
) -> list[ValidationFinding]:
    """Replace prior findings from the given sources, then insert evidence-backed drafts."""
    ensure_evidence(drafts)
    if replace_sources:
        existing_ids = db.scalars(
            select(ValidationFinding.id).where(
                ValidationFinding.application_id == application.id,
                ValidationFinding.source.in_(replace_sources),
            )
        ).all()
        if existing_ids:
            db.execute(delete(EvidenceRecord).where(EvidenceRecord.finding_id.in_(existing_ids)))
            db.execute(delete(ValidationFinding).where(ValidationFinding.id.in_(existing_ids)))

    created: list[ValidationFinding] = []
    for draft in drafts:
        finding = ValidationFinding(
            application_id=application.id,
            document_id=draft.document_id if isinstance(draft.document_id, int) else None,
            check_id=draft.check_id,
            title=draft.title,
            description=draft.description,
            severity=_severity(draft.severity),
            source=_source(draft.source),
            rule_id=draft.rule_id,
            rule_version=draft.rule_version,
            model_confidence=draft.model_confidence,
            details=draft.details,
        )
        db.add(finding)
        db.flush()
        for pointer in draft.evidence:
            db.add(
                EvidenceRecord(
                    finding_id=finding.id,
                    document_id=pointer.document_id if isinstance(pointer.document_id, int) else None,
                    page=max(0, pointer.page),
                    bbox=pointer.bbox,
                    extracted_text=pointer.extracted_text,
                    source=_source(pointer.source),
                    confidence=pointer.confidence,
                    locator=pointer.locator,
                )
            )
        created.append(finding)
    return created


def run_validation_for_application(
    db: Session, application: Application, *, include_model_checks: bool = True
) -> list[ValidationFinding]:
    institution_name = application.institution.name if application.institution else ""
    bundle = build_bundle(db, application, institution_name)
    drafts = run_validation(bundle, include_model_checks=include_model_checks)
    findings = persist_findings(
        db,
        application,
        drafts,
        replace_sources=(FindingSource.OCR, FindingSource.MODEL),
    )
    db.commit()
    _promote_status(db, application, findings)
    return findings


def run_compliance_for_application(
    db: Session, application: Application, *, on_date: date | None = None
) -> tuple[list[RuleOutcome], list[ValidationFinding]]:
    evaluation_date = on_date or datetime.now(UTC).date()
    specs = active_rule_specs(db, evaluation_date, application.application_type)
    institution_name = application.institution.name if application.institution else ""
    bundle = build_bundle(db, application, institution_name)
    outcomes = evaluate_rules(bundle, specs, on_date=evaluation_date)

    db.execute(delete(ComplianceResult).where(ComplianceResult.application_id == application.id))
    for outcome, spec in zip(outcomes, specs, strict=False):
        version_id = spec.get("rule_version_id")
        if version_id is None:  # pragma: no cover - always set by active_rule_specs
            continue
        db.add(
            ComplianceResult(
                application_id=application.id,
                rule_version_id=version_id,
                rule_key=outcome.rule_key,
                status=ComplianceStatus(outcome.status),
                message=outcome.message,
                evaluated_at=datetime.now(UTC),
                details={
                    **(outcome.details or {}),
                    "rule_title": spec.get("title"),
                    "severity": outcome.severity,
                },
            )
        )

    drafts = findings_from_outcomes(outcomes)
    findings = persist_findings(
        db, application, drafts, replace_sources=(FindingSource.RULE,)
    )
    db.commit()
    _promote_status(db, application, findings)
    return outcomes, findings


def _promote_status(db: Session, application: Application, findings: list[ValidationFinding]) -> None:
    """Move a submitted application into review when checks produced critical findings.

    Approved/rejected decisions are never overridden by automated checks.
    """
    if application.status not in (ApplicationStatus.SUBMITTED, ApplicationStatus.PROCESSING):
        return
    critical = any(finding.severity == FindingSeverity.CRITICAL for finding in findings)
    application.status = (
        ApplicationStatus.NEEDS_REVIEW if critical else ApplicationStatus.SUBMITTED
    )
    db.commit()


def delete_document_findings(db: Session, document_id: int) -> None:
    findings = db.scalars(
        select(ValidationFinding).where(ValidationFinding.document_id == document_id)
    ).all()
    for finding in findings:
        db.delete(finding)
    db.commit()
