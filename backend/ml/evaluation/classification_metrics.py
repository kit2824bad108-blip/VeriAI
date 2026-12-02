#!/usr/bin/env python
"""Document classification accuracy and macro-F1 against ground truth."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from ml.evaluation.eval_support import load_index, load_predictions  # noqa: E402
from ml.evaluation.metrics import confusion, macro_f1  # noqa: E402


def evaluate(index: dict | None = None, predictions: dict[str, dict] | None = None) -> dict:
    index = index or load_index()
    predictions = predictions or load_predictions()
    truths = {document["document_id"]: document for document in index["documents"]}
    pairs_all: list[tuple[str, str]] = []
    pairs_readable: list[tuple[str, str]] = []
    per_tier: dict[str, list[tuple[str, str]]] = {}
    for document_id, prediction in predictions.items():
        truth = truths.get(document_id)
        if truth is None or prediction.get("error"):
            continue
        pair = (truth["category"], prediction.get("detected_category") or "OTHER")
        pairs_all.append(pair)
        per_tier.setdefault(truth["quality_tier"], []).append(pair)
        if truth["quality_tier"] != "unreadable":
            pairs_readable.append(pair)

    def _summary(pairs: list[tuple[str, str]]) -> dict:
        correct = sum(1 for truth, predicted in pairs if truth == predicted)
        macro, per_label = macro_f1(pairs)
        return {
            "documents": len(pairs),
            "accuracy": round(correct / len(pairs), 4) if pairs else 0.0,
            "macro_f1": macro,
            "per_label_f1": per_label,
            "confusion": confusion(pairs),
        }

    return {
        "all": _summary(pairs_all),
        "readable": _summary(pairs_readable),
        "per_tier": {tier: _summary(pairs) for tier, pairs in sorted(per_tier.items())},
    }


def main() -> int:
    result = evaluate()
    for name in ("all", "readable"):
        values = result[name]
        print(
            f"{name:<10} documents={values['documents']:<4} "
            f"accuracy={values['accuracy']:.3f} macro-F1={values['macro_f1']:.3f}"
        )
    print("\nPer-category F1 (readable documents)")
    for label, score in sorted(result["readable"]["per_label_f1"].items()):
        print(f"  {label:<30}{score:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
