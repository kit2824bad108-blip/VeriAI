from __future__ import annotations

from datetime import date

from compliance.engine import evaluate_rules
from compliance.rule_loader import load_rule_specs, rules_effective_on
from validation.types import EvidenceBundle, EvidenceDocument, EvidencePointer


def _pointer(document_id, field, value, page=1):
    return EvidencePointer(
        document_id=document_id,
        page=page,
        bbox={"x0": 0.1, "y0": 0.2, "x1": 0.6, "y1": 0.25},
        extracted_text=f"{field}: {value}",
        source="RULE",
        locator=field,
    )


def _bundle(documents: list[EvidenceDocument], name: str = "Alpha Institute of Technology") -> EvidenceBundle:
    return EvidenceBundle(
        application_id=1,
        application_type="EXTENSION_OF_APPROVAL",
        academic_year="2026-27",
        institution_name=name,
        documents=documents,
    )


def _document(category: str, **fields) -> EvidenceDocument:
    pointers = {key: _pointer(1, key, value) for key, value in fields.items()}
    return EvidenceDocument(
        document_id=1,
        category=category,
        fields=fields,
        field_pointers=pointers,
        text=" ".join(f"{key} {value}" for key, value in fields.items()),
        page_count=1,
    )


SPECS = load_rule_specs()
REFERENCE = date(2026, 12, 2)


def test_rule_files_load_and_cover_all_categories():
    categories = {spec["category"] for spec in SPECS}
    assert categories == {
        "INSTITUTIONAL_REGISTRATION",
        "FIRE_SAFETY_CERT",
        "FACULTY_RECORD",
        "INFRASTRUCTURE_CERT",
        "BUILDING_RECORD",
        "AFFIDAVIT",
        "FINANCIAL_RECORD",
    }
    keys = [spec["rule_key"] for spec in SPECS]
    assert len(keys) == len(set(keys))
    for spec in SPECS:
        assert spec["version"].count(".") == 2  # semver


def test_every_rule_declares_a_version_and_effective_date():
    for spec in SPECS:
        assert spec["version"]
        assert date.fromisoformat(spec["effective_from"])
        assert spec["logic"]["type"]


def test_failed_rule_carries_evidence_pointer():
    bundle = _bundle([_document("FIRE_SAFETY_CERT", expiry_date="2026-01-15", institution_name="Alpha Institute of Technology")])
    outcomes = evaluate_rules(bundle, rules_effective_on(SPECS, REFERENCE, "EXTENSION_OF_APPROVAL"), on_date=REFERENCE)
    expired = next(outcome for outcome in outcomes if outcome.rule_key == "fire_safety_current")
    assert expired.status == "FAIL"
    assert expired.evidence and expired.evidence[0].extracted_text.startswith("expiry_date:")
    assert expired.evidence[0].bbox["x0"] == 0.1


def test_missing_document_is_explicit_absence_evidence():
    bundle = _bundle([])
    outcomes = evaluate_rules(bundle, rules_effective_on(SPECS, REFERENCE, "EXTENSION_OF_APPROVAL"), on_date=REFERENCE)
    fire = next(outcome for outcome in outcomes if outcome.rule_key == "fire_safety_required")
    assert fire.status == "FAIL"
    assert fire.evidence[0].document_id is None
    assert fire.evidence[0].page == 0
    assert "No FIRE_SAFETY_CERT" in fire.evidence[0].extracted_text


def test_threshold_comes_from_rule_file_and_cites_basis():
    spec = next(item for item in SPECS if item["rule_key"] == "faculty_minimum_strength")
    assert spec["logic"]["min_value"] == 12
    assert spec["logic"]["threshold_basis"]
    bundle = _bundle([_document("FACULTY_RECORD", faculty_count="7")])
    outcomes = evaluate_rules(bundle, [spec], on_date=REFERENCE)
    assert outcomes[0].status == "FAIL"
    assert outcomes[0].details["min_value"] == 12
    assert outcomes[0].details["threshold_basis"] == spec["logic"]["threshold_basis"]


def test_name_mismatch_fails_with_both_pointers():
    bundle = _bundle([_document("AFFIDAVIT", institution_name="Zeta College of Commerce")])
    spec = next(item for item in SPECS if item["rule_key"] == "institution_name_consistent")
    outcomes = evaluate_rules(bundle, [spec], on_date=REFERENCE)
    assert outcomes[0].status == "FAIL"
    assert len(outcomes[0].evidence) == 2
    assert outcomes[0].details["similarity"] < 90


def test_effective_dates_exclude_future_rules():
    future = [{**SPECS[0], "effective_from": "2030-01-01"}]
    assert rules_effective_on(future, REFERENCE, "EXTENSION_OF_APPROVAL") == []
