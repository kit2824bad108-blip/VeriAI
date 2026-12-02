#!/usr/bin/env python
"""Field-extraction precision/recall/F1 against ground truth, by document source."""

from __future__ import annotations

import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from ml.evaluation.eval_support import SCANNED_TIERS, load_index, load_predictions  # noqa: E402
from ml.evaluation.metrics import prf  # noqa: E402

DATE_FIELDS = {"issue_date", "expiry_date", "document_date"}
FIELD_NAMES = ["institution_name", "certificate_number", "issue_date", "expiry_date", "faculty_count"]


def _normalize(field: str, value: str) -> str:
    text = str(value).strip()
    if field in DATE_FIELDS:
        return text[:10]
    if field == "faculty_count":
        digits = re.sub(r"[^0-9]", "", text)
        return digits.lstrip("0") or "0"
    if field == "certificate_number":
        return text.upper().replace(" ", "")
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _score_group(document_ids: list[str], truths: dict, predictions: dict) -> dict:
    tp = fp = fn = 0
    per_field: dict[str, dict[str, int]] = {
        name: {"tp": 0, "fp": 0, "fn": 0} for name in FIELD_NAMES
    }
    for document_id in document_ids:
        truth = truths[document_id]
        expected = {name: _normalize(name, value) for name, value in truth["fields"].items()}
        predicted_list = [
            (field["field_name"], _normalize(field["field_name"], field["value"]))
            for field in predictions.get(document_id, {}).get("fields", [])
        ]
        used_truth: set[str] = set()
        for name, value in predicted_list:
            if name in expected and expected[name] == value:
                tp += 1
                per_field.setdefault(name, {"tp": 0, "fp": 0, "fn": 0})["tp"] += 1
                used_truth.add(name)
            else:
                fp += 1
                per_field.setdefault(name, {"tp": 0, "fp": 0, "fn": 0})["fp"] += 1
        for name in expected:
            if name not in used_truth:
                fn += 1
                per_field.setdefault(name, {"tp": 0, "fp": 0, "fn": 0})["fn"] += 1
    result = prf(tp, fp, fn)
    result["documents"] = len(document_ids)
    result["per_field"] = {
        name: prf(values["tp"], values["fp"], values["fn"])
        for name, values in per_field.items()
        if values["tp"] + values["fp"] + values["fn"]
    }
    return result


def evaluate(index: dict | None = None, predictions: dict[str, dict] | None = None) -> dict:
    index = index or load_index()
    predictions = predictions or load_predictions()
    truths = {document["document_id"]: document for document in index["documents"]}
    digital: list[str] = []
    scanned: list[str] = []
    unreadable: list[str] = []
    for document in index["documents"]:
        document_id = document["document_id"]
        if document_id not in predictions:
            continue
        tier = document["quality_tier"]
        if tier == "digital":
            digital.append(document_id)
        elif tier == "unreadable":
            unreadable.append(document_id)
        elif tier in SCANNED_TIERS:
            scanned.append(document_id)
    groups = {
        "digital": _score_group(digital, truths, predictions),
        "scanned_readable": _score_group(scanned, truths, predictions),
        "unreadable": _score_group(unreadable, truths, predictions),
        "all": _score_group(digital + scanned + unreadable, truths, predictions),
    }
    return groups


def main() -> int:
    groups = evaluate()
    print("Field extraction (strict value match)")
    print(f"{'group':<18}{'docs':>6}{'P':>8}{'R':>8}{'F1':>8}")
    for name, values in groups.items():
        print(
            f"{name:<18}{values['documents']:>6}{values['precision']:>8.3f}"
            f"{values['recall']:>8.3f}{values['f1']:>8.3f}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
