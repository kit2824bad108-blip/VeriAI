from __future__ import annotations

import math
from datetime import date

from rapidfuzz import fuzz

from validation.types import EvidenceBundle, EvidenceDocument

FEATURE_NAMES = [
    "page_count",
    "field_count",
    "log_text_length",
    "ocr_confidence",
    "has_issue_date",
    "has_expiry_date",
    "has_certificate_number",
    "has_institution_name",
    "expiry_days_clipped",
    "metadata_flag_count",
    "is_duplicate",
    "name_similarity",
    "is_scanned",
    "min_phash_distance",
]


def _parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def _metadata_flag_count(document: EvidenceDocument) -> int:
    metadata = document.pdf_metadata or {}
    flags = 0
    creation = metadata.get("creationDate") or metadata.get("CreationDate")
    modified = metadata.get("modDate") or metadata.get("ModDate")
    if creation and modified and str(modified) < str(creation):
        flags += 1
    if not metadata.get("producer"):
        flags += 1
    if str(metadata.get("producer", "")).lower() in {"adobe acrobat 8.0", "acrobat 5.0"}:
        flags += 1
    return flags


def _phash_pair_distance(left: str | None, right: str | None) -> int | None:
    import imagehash

    if not left or not right:
        return None
    try:
        return int(imagehash.hex_to_hash(left) - imagehash.hex_to_hash(right))
    except (ValueError, TypeError):
        return None


def features_for_document(
    document: EvidenceDocument,
    bundle: EvidenceBundle | None = None,
    *,
    today: date | None = None,
) -> list[float]:
    expiry = _parse_date(document.field("expiry_date"))
    today = today or date.today()
    days = (expiry - today).days if expiry else 0
    days = max(-365, min(730, days))
    name = document.field("institution_name")
    similarity = fuzz.token_set_ratio(name, bundle.institution_name) if (name and bundle) else 100.0
    duplicates = 0
    distances = []
    if bundle:
        duplicates = sum(
            1
            for other in bundle.documents
            if other.document_id != document.document_id and other.sha256 == document.sha256 and document.sha256
        )
        for other in bundle.documents:
            if other.document_id == document.document_id:
                continue
            distance = _phash_pair_distance(document.phash, other.phash)
            if distance is not None:
                distances.append(distance)
    min_distance = min(distances) if distances else 64
    return [
        float(document.page_count or 1),
        float(len(document.fields)),
        round(math.log1p(len(document.text)), 4),
        float(document.ocr_confidence if document.ocr_confidence is not None else 1.0),
        1.0 if document.fields.get("issue_date") else 0.0,
        1.0 if document.fields.get("expiry_date") else 0.0,
        1.0 if document.fields.get("certificate_number") else 0.0,
        1.0 if document.fields.get("institution_name") else 0.0,
        float(days),
        float(_metadata_flag_count(document)),
        float(duplicates),
        float(similarity),
        0.0 if document.has_text_layer else 1.0,
        float(min(64, min_distance)),
    ]


def feature_matrix(bundle: EvidenceBundle) -> tuple[list[list[float]], list[EvidenceDocument]]:
    return [features_for_document(document, bundle) for document in bundle.documents], list(bundle.documents)
