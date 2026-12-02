from __future__ import annotations

from validation.types import FindingDraft, RuleOutcome


def findings_from_outcomes(outcomes: list[RuleOutcome]) -> list[FindingDraft]:
    drafts: list[FindingDraft] = []
    for outcome in outcomes:
        if outcome.status != "FAIL":
            continue
        drafts.append(
            FindingDraft(
                check_id=f"compliance.{outcome.rule_key}",
                title=outcome.message,
                description=(
                    f"{outcome.message}. Rule {outcome.rule_key} "
                    f"(version {outcome.rule_version}) was evaluated "
                    f"and failed."
                ),
                severity=outcome.severity,
                source="RULE",
                document_id=(
                    outcome.evidence[0].document_id if outcome.evidence else None
                ),
                evidence=outcome.evidence,
                rule_id=outcome.rule_key,
                rule_version=outcome.rule_version,
                details=outcome.details,
            )
        )
    return drafts
