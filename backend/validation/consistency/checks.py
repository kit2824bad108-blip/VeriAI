from __future__ import annotations

import re

from rapidfuzz import fuzz

from validation.types import EvidenceBundle, EvidencePointer, FindingDraft

NAME_SIMILARITY_THRESHOLD = 90.0

CERT_NUMBER_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9/\-.]{3,30}$")

EXPECTED_FIELDS = {
    "INSTITUTIONAL_REGISTRATION": ("institution_name", "certificate_number"),
    "FIRE_SAFETY_CERT": ("institution_name", "certificate_number", "expiry_date"),
    "FACULTY_RECORD": ("institution_name", "faculty_count"),
    "INFRASTRUCTURE_CERT": ("institution_name", "certificate_number"),
    "BUILDING_RECORD": ("institution_name", "certificate_number"),
    "AFFIDAVIT": ("institution_name",),
    "FINANCIAL_RECORD": ("institution_name",),
}


def _pointer(document, field: str | None = None, *, text: str | None = None) -> EvidencePointer:
    if field:
        existing = document.field_pointers.get(field)
        if existing is not None:
            return existing
    value = document.field(field) if field else None
    return EvidencePointer(
        document_id=document.document_id,
        page=1,
        bbox=None,
        extracted_text=text or (f"{field}: {value}" if field and value else "Document content"),
        source="OCR",
        locator=field,
    )


def check_institution_names(bundle: EvidenceBundle) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    mismatches: list[tuple[object, str, float]] = []
    for document in bundle.documents:
        value = document.field("institution_name")
        if not value:
            continue
        score = fuzz.token_set_ratio(value, bundle.institution_name)
        if score < NAME_SIMILARITY_THRESHOLD:
            mismatches.append((document, value, score))

    if mismatches:
        evidence = [_pointer(document, "institution_name") for document, _value, _score in mismatches]
        worst_document, worst_value, worst_score = min(mismatches, key=lambda item: item[2])
        findings.append(
            FindingDraft(
                check_id="consistency.institution_name_mismatch",
                title="Institution name differs between documents",
                description=(
                    f"{len(mismatches)} document(s) name the institution differently from the "
                    f"registered name. Closest mismatch: '{worst_value}' vs "
                    f"'{bundle.institution_name}' (similarity {worst_score:.0f}/100)."
                ),
                severity="WARNING",
                source="OCR",
                document_id=worst_document.document_id,
                evidence=evidence,
                details={
                    "registered_name": bundle.institution_name,
                    "mismatches": [
                        {
                            "document_id": document.document_id,
                            "value": value,
                            "similarity": round(score, 1),
                        }
                        for document, value, score in mismatches
                    ],
                    "threshold": NAME_SIMILARITY_THRESHOLD,
                },
            )
        )
    return findings


def check_date_ordering(bundle: EvidenceBundle) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    for document in bundle.documents:
        issue = document.field("issue_date")
        expiry = document.field("expiry_date")
        if not issue or not expiry:
            continue
        if expiry < issue:
            findings.append(
                FindingDraft(
                    check_id="consistency.expiry_before_issue",
                    title="Validity date precedes issue date",
                    description=(
                        f"{document.category.replace('_', ' ').title()} states issue date {issue} "
                        f"but expiry date {expiry}."
                    ),
                    severity="CRITICAL",
                    source="OCR",
                    document_id=document.document_id,
                    evidence=[_pointer(document, "issue_date"), _pointer(document, "expiry_date")],
                    details={"issue_date": issue, "expiry_date": expiry},
                )
            )
    return findings


def check_certificate_consistency(bundle: EvidenceBundle) -> list[FindingDraft]:
    """The same certificate number appearing with different dates is a red flag."""
    findings: list[FindingDraft] = []
    seen: dict[str, list[tuple[object, str, str]]] = {}
    for document in bundle.documents:
        number = document.field("certificate_number")
        issue = document.field("issue_date")
        if not number or not issue:
            continue
        seen.setdefault(number, []).append((document, issue, document.category))

    for number, entries in seen.items():
        dates = {issue for _document, issue, _category in entries}
        if len(dates) > 1 and len(entries) > 1:
            findings.append(
                FindingDraft(
                    check_id="consistency.certificate_date_conflict",
                    title="Same certificate number carries conflicting dates",
                    description=(
                        f"Certificate {number} appears in {len(entries)} documents with different "
                        f"issue dates ({', '.join(sorted(dates))})."
                    ),
                    severity="WARNING",
                    source="OCR",
                    document_id=entries[0][0].document_id,
                    evidence=[_pointer(document, "certificate_number") for document, _i, _c in entries],
                    details={"certificate_number": number, "dates": sorted(dates)},
                )
            )
    return findings


def check_faculty_counts(bundle: EvidenceBundle) -> list[FindingDraft]:
    faculty_doc = next(iter(bundle.by_category("FACULTY_RECORD")), None)
    infrastructure_doc = next(iter(bundle.by_category("INFRASTRUCTURE_CERT")), None)
    if faculty_doc is None or infrastructure_doc is None:
        return []
    left = faculty_doc.field("faculty_count")
    right = infrastructure_doc.field("faculty_count")
    if not left or not right:
        return []
    try:
        left_value, right_value = int(left), int(right)
    except (TypeError, ValueError):
        return []
    if left_value == right_value:
        return []
    return [
        FindingDraft(
            check_id="consistency.faculty_count_mismatch",
            title="Faculty strength differs between records",
            description=(
                f"The faculty record states {left_value} faculty members while the infrastructure "
                f"certificate states {right_value}."
            ),
            severity="WARNING",
            source="OCR",
            document_id=faculty_doc.document_id,
            evidence=[
                _pointer(faculty_doc, "faculty_count"),
                _pointer(infrastructure_doc, "faculty_count"),
            ],
            details={"faculty_record": left_value, "infrastructure_cert": right_value},
        )
    ]


def check_missing_fields(bundle: EvidenceBundle) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    for document in bundle.documents:
        expected = EXPECTED_FIELDS.get(document.category, ())
        missing = [field for field in expected if not document.field(field)]
        if not missing:
            continue
        severity = "WARNING" if len(missing) >= 2 else "INFO"
        scanned = not document.has_text_layer
        findings.append(
            FindingDraft(
                check_id="consistency.missing_fields",
                title="Expected fields could not be read",
                description=(
                    f"{len(missing)} expected field(s) were not found in "
                    f"{document.category.replace('_', ' ').lower()}: {', '.join(missing)}."
                    + (f" OCR mean confidence was {document.ocr_confidence:.2f}." if scanned and document.ocr_confidence is not None else "")
                ),
                severity=severity,
                source="OCR",
                document_id=document.document_id,
                evidence=[
                    _pointer(
                        document,
                        text=(
                            f"No readable value for {field} in the document text "
                            f"({len(document.text)} characters extracted)"
                        ),
                    )
                    for field in missing
                ],
                details={"missing_fields": missing, "has_text_layer": document.has_text_layer},
            )
        )
    return findings


def run_consistency_checks(bundle: EvidenceBundle) -> list[FindingDraft]:
    return [
        *check_institution_names(bundle),
        *check_date_ordering(bundle),
        *check_certificate_consistency(bundle),
        *check_faculty_counts(bundle),
        *check_missing_fields(bundle),
    ]
