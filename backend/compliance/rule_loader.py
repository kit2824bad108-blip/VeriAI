from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from compliance.engine import RULE_LOGIC_TYPES

RULES_DIR = Path(__file__).resolve().parent / "rules"
REQUIRED_RULE_FIELDS = (
    "rule_key",
    "category",
    "title",
    "description",
    "severity",
    "version",
    "effective_from",
    "logic",
)


class RuleValidationError(ValueError):
    pass


def _validate_rule(rule: dict, source: Path) -> None:
    for key in REQUIRED_RULE_FIELDS:
        if key not in rule or rule[key] in (None, ""):
            raise RuleValidationError(f"{source.name}: rule is missing '{key}'")
    logic = rule["logic"]
    if not isinstance(logic, dict) or logic.get("type") not in RULE_LOGIC_TYPES:
        raise RuleValidationError(
            f"{source.name}: rule '{rule['rule_key']}' has unsupported logic type "
            f"{logic.get('type') if isinstance(logic, dict) else logic!r}"
        )
    if logic["type"] in ("minimum_value",) and "threshold_basis" not in logic:
        raise RuleValidationError(
            f"{source.name}: threshold rule '{rule['rule_key']}' must cite a threshold_basis"
        )
    if rule["severity"] not in ("INFO", "WARNING", "CRITICAL"):
        raise RuleValidationError(f"{source.name}: invalid severity {rule['severity']!r}")


def load_rule_specs(rules_dir: Path | None = None) -> list[dict]:
    """Read every JSON rule file, validate it and return versioned specs."""
    directory = rules_dir or RULES_DIR
    specs: list[dict] = []
    keys: set[str] = set()
    for path in sorted(directory.rglob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema_version") != "1.0":
            raise RuleValidationError(f"{path.name}: unsupported schema_version")
        for rule in payload.get("rules", []):
            _validate_rule(rule, path)
            if rule["rule_key"] in keys:
                raise RuleValidationError(f"Duplicate rule_key {rule['rule_key']}")
            keys.add(rule["rule_key"])
            spec = dict(rule)
            spec["source_file"] = str(path.relative_to(directory))
            specs.append(spec)
    return specs


def rules_effective_on(specs: list[dict], on_date: date, application_type: str) -> list[dict]:
    selected: list[dict] = []
    for spec in specs:
        effective_from = date.fromisoformat(spec["effective_from"])
        effective_to = date.fromisoformat(spec["effective_to"]) if spec.get("effective_to") else None
        if effective_from > on_date:
            continue
        if effective_to is not None and effective_to < on_date:
            continue
        applies_to = spec.get("applies_to") or []
        if applies_to and application_type not in applies_to:
            continue
        selected.append(spec)
    return selected
