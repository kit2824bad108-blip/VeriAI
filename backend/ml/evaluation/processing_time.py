#!/usr/bin/env python
"""Measured processing time per document from the cached pipeline run."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from ml.evaluation.eval_support import load_index, load_predictions  # noqa: E402
from ml.evaluation.metrics import mean, median  # noqa: E402


def evaluate(index: dict | None = None, predictions: dict[str, dict] | None = None) -> dict:
    index = index or load_index()
    predictions = predictions or load_predictions()
    truths = {document["document_id"]: document for document in index["documents"]}
    per_tier: dict[str, list[float]] = {}
    for document_id, prediction in predictions.items():
        truth = truths.get(document_id)
        if truth is None or prediction.get("seconds") is None:
            continue
        per_tier.setdefault(truth["quality_tier"], []).append(float(prediction["seconds"]))
    all_values = [value for values in per_tier.values() for value in values]
    return {
        "overall": {
            "documents": len(all_values),
            "mean_seconds": mean(all_values),
            "median_seconds": median(all_values),
            "max_seconds": round(max(all_values), 3) if all_values else 0.0,
            "p95_seconds": round(sorted(all_values)[int(len(all_values) * 0.95) - 1], 3)
            if all_values
            else 0.0,
        },
        "per_tier": {
            tier: {
                "documents": len(values),
                "mean_seconds": mean(values),
                "median_seconds": median(values),
            }
            for tier, values in sorted(per_tier.items())
        },
        "hardware_note": "Measured on this development machine's CPU; not a production benchmark.",
    }


def main() -> int:
    result = evaluate()
    overall = result["overall"]
    print(
        f"Processing: mean {overall['mean_seconds']:.3f}s, median {overall['median_seconds']:.3f}s, "
        f"p95 {overall['p95_seconds']:.3f}s over {overall['documents']} documents"
    )
    for tier, values in result["per_tier"].items():
        print(f"  {tier:<16} {values['documents']:>4} docs  mean {values['mean_seconds']:.3f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
