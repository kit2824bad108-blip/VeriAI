from __future__ import annotations

import logging
from datetime import date

from compliance.rule_loader import load_rule_specs
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.rule import ComplianceRule, ComplianceRuleVersion

logger = logging.getLogger("veriai.rules")


def sync_rules(db: Session) -> int:
    """Insert any rule version that is not yet stored. Existing versions are immutable.

    Rules live in JSON (editable without code changes); the database keeps the
    version history that findings cite. A changed rule must bump its semver, which
    creates a new row rather than rewriting history.
    """
    created = 0
    for spec in load_rule_specs():
        rule = db.scalar(select(ComplianceRule).where(ComplianceRule.rule_key == spec["rule_key"]))
        if rule is None:
            rule = ComplianceRule(
                rule_key=spec["rule_key"],
                category=spec["category"],
                title=spec["title"],
                description=spec["description"],
                severity=spec["severity"],
                is_active=True,
            )
            db.add(rule)
            db.flush()
        existing = db.scalar(
            select(ComplianceRuleVersion).where(
                ComplianceRuleVersion.rule_id == rule.id,
                ComplianceRuleVersion.version == spec["version"],
            )
        )
        if existing is None:
            db.add(
                ComplianceRuleVersion(
                    rule_id=rule.id,
                    version=spec["version"],
                    effective_from=date.fromisoformat(spec["effective_from"]),
                    effective_to=date.fromisoformat(spec["effective_to"])
                    if spec.get("effective_to")
                    else None,
                    spec=spec,
                )
            )
            created += 1
    db.commit()
    if created:
        logger.info("Seeded %s compliance rule version(s)", created)
    return created


def active_rule_specs(db: Session, on_date: date, application_type: str) -> list[dict]:
    """Return database specs effective on a date, tagged with their version row id."""
    rows = db.execute(
        select(ComplianceRuleVersion, ComplianceRule)
        .join(ComplianceRule, ComplianceRuleVersion.rule_id == ComplianceRule.id)
        .where(ComplianceRule.is_active.is_(True))
        .order_by(ComplianceRule.rule_key)
    ).all()
    specs: list[dict] = []
    for version, rule in rows:
        if version.effective_from > on_date:
            continue
        if version.effective_to is not None and version.effective_to < on_date:
            continue
        spec = dict(version.spec or {})
        applies_to = spec.get("applies_to") or []
        if applies_to and application_type not in applies_to:
            continue
        spec["rule_version_id"] = version.id
        spec["rule_key"] = rule.rule_key
        spec["category"] = spec.get("category", rule.category)
        spec["severity"] = spec.get("severity", rule.severity)
        spec["version"] = version.version
        specs.append(spec)
    return specs
