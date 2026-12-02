from __future__ import annotations

from datetime import date, datetime

from rapidfuzz import fuzz
from validation.types import EvidenceBundle, EvidenceDocument, EvidencePointer, RuleOutcome

RULE_LOGIC_TYPES = {
    "required_document",
    "document_validity",
    "required_field",
    "minimum_value",
    "cross_document_match",
    "dates_ordered",
}


def _absence_pointer(message: str) -> EvidencePointer:
    return EvidencePointer(
        document_id=None,
        page=0,
        bbox=None,
        extracted_text=message,
        source="RULE",
        locator="application",
    )


def _field_pointer(document: EvidenceDocument, field: str) -> EvidencePointer | None:
    pointer = document.field_pointers.get(field)
    if pointer is not None:
        return pointer
    value = document.fields.get(field)
    if value is None:
        return None
    return EvidencePointer(
        document_id=document.document_id,
        page=1,
        bbox=None,
        extracted_text=f"{field}: {value}",
        source="RULE",
        locator=field,
    )


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _documents(bundle: EvidenceBundle, category: str) -> list[EvidenceDocument]:
    docs = bundle.by_category(category)
    if docs:
        return docs
    # Fall back to the classifier's opinion when a document was declared as OTHER.
    return [doc for doc in bundle.documents if doc.detected_category == category]


def _required_document(spec: dict, bundle: EvidenceBundle) -> RuleOutcome:
    category = spec["logic"]["document_category"]
    docs = _documents(bundle, category)
    if docs:
        first = docs[0]
        return RuleOutcome(
            rule_key=spec["rule_key"],
            rule_version=spec["version"],
            status="PASS",
            message=f"{category.replace('_', ' ').title()} present",
            severity=spec["severity"],
            evidence=[
                EvidencePointer(
                    document_id=first.document_id,
                    page=1,
                    bbox=None,
                    extracted_text=f"Document supplied with declared category {category}",
                    source="RULE",
                    locator="document",
                )
            ],
        )
    return RuleOutcome(
        rule_key=spec["rule_key"],
        rule_version=spec["version"],
        status="FAIL",
        message=(
            f"Missing required document: {category} "
            f"({category.replace('_', ' ').lower()})"
        ),
        severity=spec["severity"],
        evidence=[_absence_pointer(f"No {category} document present in this application")],
        details={"document_category": category},
    )


def _document_validity(spec: dict, bundle: EvidenceBundle, on_date: date) -> RuleOutcome:
    logic = spec["logic"]
    category = logic["document_category"]
    docs = _documents(bundle, category)
    if not docs:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "NOT_APPLICABLE",
            f"No {category} document to validate", spec["severity"],
        )
    min_days = int(logic.get("min_valid_days", 0))
    for document in docs:
        expiry = _parse_date(document.field(logic["expiry_field"]))
        if expiry is None:
            continue
        days_remaining = (expiry - on_date).days
        pointer = _field_pointer(document, logic["expiry_field"])
        if days_remaining < min_days:
            return RuleOutcome(
                spec["rule_key"], spec["version"], "FAIL",
                f"{category.replace('_', ' ').title()} expired on {expiry.isoformat()}",
                spec["severity"],
                evidence=[pointer] if pointer else [_absence_pointer("Expiry date unavailable")],
                details={"expiry_date": expiry.isoformat(), "days_remaining": days_remaining},
            )
    return RuleOutcome(
        spec["rule_key"], spec["version"], "PASS",
        f"{category.replace('_', ' ').title()} is within validity",
        spec["severity"],
    )


def _required_field(spec: dict, bundle: EvidenceBundle) -> RuleOutcome:
    logic = spec["logic"]
    category = logic["document_category"]
    docs = _documents(bundle, category)
    if not docs:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "NOT_APPLICABLE",
            f"No {category} document present", spec["severity"],
        )
    document = docs[0]
    value = document.field(logic["field"])
    if value:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "PASS",
            f"{logic['field']} stated: {value}", spec["severity"],
        )
    return RuleOutcome(
        spec["rule_key"], spec["version"], "FAIL",
        f"{category.replace('_', ' ').title()} does not state {logic['field'].replace('_', ' ')}",
        spec["severity"],
        evidence=[
            EvidencePointer(
                document_id=document.document_id,
                page=1,
                bbox=None,
                extracted_text=f"Readable text of the document contains no {logic['field']} value",
                source="OCR" if not document.has_text_layer else "RULE",
                locator=logic["field"],
            )
        ],
        details={"missing_field": logic["field"]},
    )


def _minimum_value(spec: dict, bundle: EvidenceBundle) -> RuleOutcome:
    logic = spec["logic"]
    docs = _documents(bundle, logic["document_category"])
    if not docs:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "NOT_APPLICABLE",
            f"No {logic['document_category']} document present", spec["severity"],
        )
    document = docs[0]
    raw = document.field(logic["field"])
    if raw is None:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "NOT_APPLICABLE",
            f"{logic['field']} not stated; see the required-field rule", spec["severity"],
        )
    try:
        value = float(str(raw).strip())
    except ValueError:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "ERROR",
            f"{logic['field']} value is not numeric: {raw!r}", spec["severity"],
            details={"value": raw},
        )
    minimum = float(logic["min_value"])
    pointer = _field_pointer(document, logic["field"])
    if value < minimum:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "FAIL",
            f"{logic['field']} is {value:g}, below the configured minimum of {minimum:g}",
            spec["severity"],
            evidence=[pointer] if pointer else [_absence_pointer("Value pointer unavailable")],
            details={
                "value": value,
                "min_value": minimum,
                "threshold_basis": logic.get("threshold_basis"),
            },
        )
    return RuleOutcome(
        spec["rule_key"], spec["version"], "PASS",
        f"{logic['field']} is {value:g}, meeting the configured minimum of {minimum:g}",
        spec["severity"],
        details={"value": value, "min_value": minimum, "threshold_basis": logic.get("threshold_basis")},
    )


def _cross_document_match(spec: dict, bundle: EvidenceBundle) -> RuleOutcome:
    logic = spec["logic"]
    field = logic["field"]
    threshold = float(logic.get("min_similarity", 90))
    reference = bundle.institution_name if logic.get("reference") == "institution" else None
    observed: list[tuple[EvidenceDocument, str]] = []
    for document in bundle.documents:
        value = document.field(field)
        if value:
            observed.append((document, value))
    if not observed:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "NOT_APPLICABLE",
            f"No {field} value extracted from any document", spec["severity"],
        )

    mismatches = []
    for document, value in observed:
        score = fuzz.token_set_ratio(value, reference) if reference else 100.0
        if score < threshold:
            mismatches.append((document, value, score))
    if not mismatches:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "PASS",
            f"{field.replace('_', ' ').title()} matches the institution record",
            spec["severity"],
        )

    document, value, score = min(mismatches, key=lambda item: item[2])
    pointer = _field_pointer(document, field) or EvidencePointer(
        document_id=document.document_id, page=1, bbox=None,
        extracted_text=f"{field}: {value}", source="RULE", locator=field,
    )
    reference_pointer = EvidencePointer(
        document_id=None, page=0, bbox=None,
        extracted_text=f"Registered institution name: {reference}", source="RULE", locator="institution",
    )
    return RuleOutcome(
        spec["rule_key"], spec["version"], "FAIL",
        f"{field.replace('_', ' ').title()} '{value}' does not match '{reference}' "
        f"(similarity {score:.0f} < {threshold:.0f})",
        spec["severity"],
        evidence=[pointer, reference_pointer],
        details={"value": value, "reference": reference, "similarity": round(score, 1), "threshold": threshold},
    )


def _dates_ordered(spec: dict, bundle: EvidenceBundle) -> RuleOutcome:
    logic = spec["logic"]
    docs = _documents(bundle, logic["document_category"])
    if not docs:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "NOT_APPLICABLE",
            f"No {logic['document_category']} document present", spec["severity"],
        )
    document = docs[0]
    issue = _parse_date(document.field(logic["issue_field"]))
    expiry = _parse_date(document.field(logic["expiry_field"]))
    if issue is None or expiry is None:
        return RuleOutcome(
            spec["rule_key"], spec["version"], "NOT_APPLICABLE",
            "Issue or expiry date is not stated", spec["severity"],
        )
    if expiry < issue:
        pointer = _field_pointer(document, logic["expiry_field"])
        return RuleOutcome(
            spec["rule_key"], spec["version"], "FAIL",
            f"Validity date {expiry.isoformat()} precedes issue date {issue.isoformat()}",
            spec["severity"],
            evidence=[pointer] if pointer else [_absence_pointer("Date pointer unavailable")],
            details={"issue_date": issue.isoformat(), "expiry_date": expiry.isoformat()},
        )
    return RuleOutcome(
        spec["rule_key"], spec["version"], "PASS",
        f"Validity date {expiry.isoformat()} follows issue date {issue.isoformat()}",
        spec["severity"],
    )


def evaluate_rules(
    bundle: EvidenceBundle,
    specs: list[dict],
    *,
    on_date: date | None = None,
) -> list[RuleOutcome]:
    """Evaluate every applicable rule. Pure function: no database, no API imports."""
    evaluation_date = on_date or datetime.now(tz=None).date()
    outcomes: list[RuleOutcome] = []
    for spec in specs:
        logic = spec["logic"]
        kind = logic["type"]
        try:
            if kind == "required_document":
                outcome = _required_document(spec, bundle)
            elif kind == "document_validity":
                outcome = _document_validity(spec, bundle, evaluation_date)
            elif kind == "required_field":
                outcome = _required_field(spec, bundle)
            elif kind == "minimum_value":
                outcome = _minimum_value(spec, bundle)
            elif kind == "cross_document_match":
                outcome = _cross_document_match(spec, bundle)
            elif kind == "dates_ordered":
                outcome = _dates_ordered(spec, bundle)
            else:  # pragma: no cover - guarded by the loader
                outcome = RuleOutcome(
                    spec["rule_key"], spec["version"], "ERROR",
                    f"Unsupported logic type {kind}", spec["severity"],
                )
        except Exception as exc:  # pragma: no cover - defensive per-rule isolation
            outcome = RuleOutcome(
                spec["rule_key"], spec["version"], "ERROR",
                f"Rule evaluation failed: {type(exc).__name__}: {exc}", spec["severity"],
            )
        outcomes.append(outcome)
    return outcomes
