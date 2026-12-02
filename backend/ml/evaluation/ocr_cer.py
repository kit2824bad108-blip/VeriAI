#!/usr/bin/env python
"""OCR character error rate per scan-quality tier, measured against ground truth."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from ml.evaluation.eval_support import load_index, load_predictions  # noqa: E402
from ml.evaluation.metrics import character_error_rate, mean  # noqa: E402


def evaluate(index: dict | None = None, predictions: dict[str, dict] | None = None) -> dict:
    index = index or load_index()
    predictions = predictions or load_predictions()
    truths = {document["document_id"]: document for document in index["documents"]}
    per_tier: dict[str, list[float]] = {}
    per_document: list[dict] = []
    for document_id, prediction in predictions.items():
        if prediction.get("has_text_layer"):
            continue
        truth = truths.get(document_id)
        if truth is None:
            continue
        hypothesis = prediction.get("text", "")
        reference = truth.get("reference_text", "")
        cer = character_error_rate(reference, hypothesis)
        tier = truth["quality_tier"]
        per_tier.setdefault(tier, []).append(cer)
        per_document.append(
            {
                "document_id": document_id,
                "tier": tier,
                "cer": round(cer, 4),
                "ocr_confidence": prediction.get("ocr_confidence"),
                "reference_chars": len(reference),
            }
        )
    summary = {
        "tiers": {
            tier: {
                "documents": len(values),
                "mean_cer": mean(values),
                "max_cer": round(max(values), 4),
                "chars": sum(
                    item["reference_chars"]
                    for item in per_document
                    if item["tier"] == tier
                ),
            }
            for tier, values in sorted(per_tier.items())
        },
        "overall": {
            "documents": len(per_document),
            "mean_cer": mean([item["cer"] for item in per_document]),
        },
        "documents": per_document,
    }
    return summary


def main() -> int:
    summary = evaluate()
    print("OCR character error rate (lower is better)")
    print(f"{'tier':<16}{'docs':>6}{'mean CER':>10}{'max CER':>10}{'ref chars':>11}")
    for tier, values in summary["tiers"].items():
        print(
            f"{tier:<16}{values['documents']:>6}{values['mean_cer']:>10.3f}"
            f"{values['max_cer']:>10.3f}{values['chars']:>11}"
        )
    print(
        f"Overall mean CER across {summary['overall']['documents']} scanned pages: "
        f"{summary['overall']['mean_cer']:.3f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
