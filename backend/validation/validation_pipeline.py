from __future__ import annotations

from validation.anomaly.detector import (
    anomaly_findings,
    metadata_findings,
    readability_findings,
    tamper_findings,
)
from validation.consistency.checks import run_consistency_checks
from validation.duplicate.detector import detect_duplicates
from validation.evidence.guard import ensure_evidence
from validation.types import EvidenceBundle, FindingDraft

SEVERITY_ORDER = {"CRITICAL": 0, "WARNING": 1, "INFO": 2}


def run_validation(bundle: EvidenceBundle, *, include_model_checks: bool = True) -> list[FindingDraft]:
    """Run every validation family. Pure: callers persist the returned drafts."""
    drafts: list[FindingDraft] = []
    drafts.extend(run_consistency_checks(bundle))
    drafts.extend(detect_duplicates(bundle))
    if include_model_checks:
        drafts.extend(metadata_findings(bundle))
        drafts.extend(tamper_findings(bundle))
        drafts.extend(anomaly_findings(bundle))
    drafts.extend(readability_findings(bundle))
    drafts.sort(key=lambda draft: (SEVERITY_ORDER.get(draft.severity, 9), draft.check_id))
    return ensure_evidence(drafts)
