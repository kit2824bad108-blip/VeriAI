#!/usr/bin/env python
"""Exact and near-duplicate detection metrics against seeded duplicates."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from validation.duplicate.detector import detect_duplicates  # noqa: E402

from ml.evaluation.eval_support import build_bundles, load_index, load_predictions  # noqa: E402
from ml.evaluation.metrics import prf  # noqa: E402


def evaluate(index: dict | None = None, predictions: dict[str, dict] | None = None) -> dict:
    index = index or load_index()
    predictions = predictions if predictions is not None else load_predictions()
    bundles = build_bundles(index, predictions)
    expected_pairs: set[tuple[str, str]] = set()
    for document in index["documents"]:
        if document.get("duplicate_of"):
            expected_pairs.add(tuple(sorted((document["document_id"], document["duplicate_of"]))))

    predicted_pairs: set[tuple[str, str]] = set()
    for bundle in bundles.values():
        findings = detect_duplicates(bundle)
        for finding in findings:
            if finding.check_id != "duplicate.exact":
                continue
            document_ids = sorted(str(item) for item in (finding.details or {}).get("document_ids", []))
            for index_left in range(len(document_ids)):
                for index_right in range(index_left + 1, len(document_ids)):
                    predicted_pairs.add((document_ids[index_left], document_ids[index_right]))

    true_positives = len(expected_pairs & predicted_pairs)
    false_positives = len(predicted_pairs - expected_pairs)
    false_negatives = len(expected_pairs - predicted_pairs)
    exact = prf(true_positives, false_positives, false_negatives)
    exact["expected_pairs"] = len(expected_pairs)
    exact["predicted_pairs"] = len(predicted_pairs)

    applications_with_duplicates = {
        application["application_id"]
        for application in index["applications"]
        if "duplicate.exact" in application.get("expected_findings", [])
    }
    detected_applications = set()
    for application_id in applications_with_duplicates:
        bundle = bundles[application_id]
        if any(finding.check_id == "duplicate.exact" for finding in detect_duplicates(bundle)):
            detected_applications.add(application_id)
    exact["application_recall"] = (
        round(len(detected_applications) / len(applications_with_duplicates), 4)
        if applications_with_duplicates
        else 0.0
    )

    return {
        "exact": exact,
        "near_duplicate": {
            "measured": False,
            "note": (
                "No near-duplicate pairs are seeded in this corpus, so near-duplicate recall is "
                "unmeasured. The detector is implemented; add seeded pairs before claiming a number."
            ),
        },
        "applications_with_duplicates": sorted(applications_with_duplicates),
    }


def main() -> int:
    result = evaluate()
    exact = result["exact"]
    print(
        f"Exact duplicates: P={exact['precision']:.3f} R={exact['recall']:.3f} "
        f"F1={exact['f1']:.3f} (pairs={exact['expected_pairs']})"
    )
    print(f"Near duplicates: unmeasured ({result['near_duplicate']['note']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
