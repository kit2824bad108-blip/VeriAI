from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from validation.types import EvidenceBundle, EvidenceDocument, EvidencePointer

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ANNOTATIONS = PROJECT_ROOT / "datasets" / "annotations" / "index.json"
PREDICTIONS = PROJECT_ROOT / "datasets" / "processed" / "pipeline_predictions.json"

SCANNED_TIERS = {"scan_clean", "scan_poor", "scan_tampered"}


def load_index(path: Path | None = None) -> dict:
    with (path or ANNOTATIONS).open(encoding="utf-8") as handle:
        return json.load(handle)


def load_predictions(path: Path | None = None) -> dict[str, dict]:
    payload = json.loads((path or PREDICTIONS).read_text(encoding="utf-8"))
    return payload["documents"]


def reference_date(index: dict) -> date:
    return date.fromisoformat(index["reference_date"])


def _pointer(document_id: str, field: str, value: str, page: int = 1) -> EvidencePointer:
    return EvidencePointer(
        document_id=document_id,
        page=page,
        bbox=None,
        extracted_text=f"{field}: {value}",
        source="OCR",
        locator=field,
    )


def build_document(truth: dict, prediction: dict | None, *, use_truth_fields: bool = False) -> EvidenceDocument:
    if use_truth_fields:
        fields = dict(truth.get("fields", {}))
        pointers = {
            name: _pointer(truth["document_id"], name, value) for name, value in fields.items()
        }
        text = truth.get("reference_text", "")
    else:
        fields = {}
        pointers = {}
        for field in (prediction or {}).get("fields", []):
            fields[field["field_name"]] = field["value"]
            pointers[field["field_name"]] = EvidencePointer(
                document_id=truth["document_id"],
                page=field["page"],
                bbox=field["bbox"],
                extracted_text=field["text"],
                source="OCR",
                confidence=field["confidence"],
                locator=field["field_name"],
            )
        text = (prediction or {}).get("text", "")

    return EvidenceDocument(
        document_id=truth["document_id"],
        category=truth["category"],
        fields=fields,
        field_pointers=pointers,
        text=text,
        page_count=(prediction or {}).get("page_count") or 1,
        has_text_layer=(prediction or {}).get("has_text_layer", truth["quality_tier"] == "digital"),
        ocr_confidence=(prediction or {}).get("ocr_confidence"),
        sha256=truth.get("sha256", ""),
        phash=(prediction or {}).get("phash"),
        pdf_metadata=(prediction or {}).get("pdf_metadata"),
        detected_category=(prediction or {}).get("detected_category"),
        stored_path=str(PROJECT_ROOT / truth["file"]),
    )


def build_bundles(
    index: dict | None = None,
    predictions: dict[str, dict] | None = None,
    *,
    use_truth_fields: bool = False,
) -> dict[str, EvidenceBundle]:
    index = index or load_index()
    predictions = predictions if predictions is not None else load_predictions()
    truths = {document["document_id"]: document for document in index["documents"]}
    bundles: dict[str, EvidenceBundle] = {}
    for application in index["applications"]:
        documents = [
            build_document(truths[document_id], predictions.get(document_id), use_truth_fields=use_truth_fields)
            for document_id in application["documents"]
            if document_id in truths
        ]
        bundles[application["application_id"]] = EvidenceBundle(
            application_id=application["application_id"],
            application_type=application["application_type"],
            academic_year=application["academic_year"],
            institution_name=application["institution_name"],
            institution_code=application["institution_code"],
            documents=documents,
        )
    return bundles


def truth_documents(index: dict) -> dict[str, dict]:
    return {document["document_id"]: document for document in index["documents"]}


def expected_check_ids(application: dict) -> set[str]:
    return set(application.get("expected_findings", []))
