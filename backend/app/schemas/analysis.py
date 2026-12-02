from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel

RECOMMENDED_ACTIONS = {
    "consistency.institution_name_mismatch": (
        "Confirm the institution's registered legal name and ask for a corrected document."
    ),
    "consistency.expiry_before_issue": (
        "Ask the issuing body to correct the certificate dates before relying on it."
    ),
    "consistency.faculty_count_mismatch": (
        "Request a reconciled faculty list for the academic year."
    ),
    "consistency.missing_fields": (
        "Request a readable copy, or verify the missing field against the source document."
    ),
    "consistency.certificate_date_conflict": (
        "Check which certificate version is current with the issuing authority."
    ),
    "duplicate.exact": "Confirm whether the duplicate upload is intentional and remove the extra copy.",
    "duplicate.near": "Compare the two page images to confirm they are different documents.",
    "metadata.anomaly": "Confirm document provenance with the issuing authority.",
    "metadata.image_tamper": (
        "Ask for the original issued copy; the scan shows signs of editing that need verification."
    ),
    "ocr.low_readability": "Request a clearer scan or the original issued document.",
    "anomaly.structured": "Give this document a manual review before relying on its data.",
}


def recommended_action(check_id: str) -> str:
    if check_id.startswith("compliance."):
        return (
            "Review the cited rule version and evidence, then request a correction or record an "
            "officer decision. The rule is configurable and not an official regulatory finding."
        )
    return RECOMMENDED_ACTIONS.get(
        check_id, "Review the cited evidence before making a decision."
    )


class EvidenceOut(ORMModel):
    id: int
    document_id: int | None
    page: int
    bbox: dict | None
    extracted_text: str
    source: str
    confidence: float | None
    locator: str | None


def serialize_evidence(evidence) -> EvidenceOut:
    return EvidenceOut(
        id=evidence.id,
        document_id=evidence.document_id,
        page=evidence.page,
        bbox=evidence.bbox,
        extracted_text=evidence.extracted_text,
        source=evidence.source.value if hasattr(evidence.source, "value") else evidence.source,
        confidence=evidence.confidence,
        locator=evidence.locator,
    )


class FindingOut(ORMModel):
    id: int
    application_id: int
    document_id: int | None
    check_id: str
    title: str
    description: str
    severity: str
    source: str
    rule_id: str | None
    rule_version: str | None
    model_confidence: float | None
    details: dict | None
    created_at: datetime
    evidence: list[EvidenceOut] = []
    recommended_action: str = ""


class ValidationSummary(BaseModel):
    application_id: int
    documents_processed: int
    documents_pending: int
    findings: list[FindingOut]
    severity_counts: dict[str, int]
    run_at: datetime | None = None


class ComplianceResultOut(BaseModel):
    id: int
    rule_key: str
    rule_title: str | None
    rule_version: str
    status: str
    severity: str | None
    message: str
    evaluated_at: datetime
    details: dict | None
    evidence: list[EvidenceOut] = []


class ComplianceSummary(BaseModel):
    application_id: int
    rules_evaluated: int
    counts: dict[str, int]
    results: list[ComplianceResultOut]
    evaluated_at: datetime | None = None
    rule_file_notice: str = (
        "Rules are versioned, configurable JSON representations. They are not official "
        "regulatory findings and do not constitute AICTE integration."
    )


class ReportSummary(BaseModel):
    application_id: int
    report_available: bool
    generated_at: datetime | None
    sha256: str | None
    finding_counts: dict[str, int]
    compliance_counts: dict[str, int]
    latest_decision: str | None
    download_path: str


class VerificationOut(BaseModel):
    document_id: int
    qr_payloads: list[str]
    qr_registry_status: str
    qr_notice: str
    signature_status: str
    signature_notice: str
