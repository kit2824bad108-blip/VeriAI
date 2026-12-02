#!/usr/bin/env python
"""Train and evaluate the Isolation Forest, and save the model used by validation.

Threshold is selected on a held-out slice of healthy documents, so the reported
false-positive rate is measured rather than assumed.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from validation.anomaly.features import FEATURE_NAMES, features_for_document  # noqa: E402

from ml.evaluation.eval_support import build_bundles, load_index, load_predictions  # noqa: E402
from ml.evaluation.metrics import prf  # noqa: E402

MODEL_PATH = PROJECT_ROOT / "backend" / "ml" / "models" / "anomaly_iforest.joblib"
STRUCTURAL_SCENARIOS = {"unreadable_scan", "tampered_image", "suspicious_pdf_metadata", "expired_certificate"}


def _rows_for_application(bundle):
    return [(document, features_for_document(document, bundle)) for document in bundle.documents]


def train_and_evaluate(index: dict | None = None, predictions: dict[str, dict] | None = None) -> dict:
    from sklearn.ensemble import IsolationForest

    index = index or load_index()
    predictions = predictions if predictions is not None else load_predictions()
    bundles = build_bundles(index, predictions)
    applications = {application["application_id"]: application for application in index["applications"]}
    truths = {document["document_id"]: document for document in index["documents"]}

    healthy: list[list[float]] = []
    labelled: list[tuple[str, list[float], bool]] = []
    for application_id, bundle in bundles.items():
        scenario = applications[application_id]["scenario"]
        for document, row in _rows_for_application(bundle):
            truth = truths.get(str(document.document_id), {})
            structural = bool(truth.get("tampered") or truth.get("metadata_anomaly"))
            is_anomaly = scenario != "valid" or structural
            if scenario == "valid":
                healthy.append(row)
            labelled.append((str(document.document_id), row, is_anomaly))

    rng = random.Random(42)
    rng.shuffle(healthy)
    split = int(len(healthy) * 0.7)
    train_rows, holdout_rows = healthy[:split], healthy[split:]

    model = IsolationForest(
        n_estimators=200, random_state=42, contamination="auto", max_samples="auto", n_jobs=1
    )
    model.fit(train_rows)
    import numpy as np

    holdout_scores = (
        np.asarray(model.decision_function(holdout_rows)) if holdout_rows else np.array([0.0])
    )
    # 5th percentile of held-out healthy documents: the false-positive budget the
    # operator is accepting, rather than a guess at a "good" score.
    threshold = float(np.percentile(holdout_scores, 5))

    predictions_rows = [(document_id, row, anomaly) for document_id, row, anomaly in labelled]
    scores = model.decision_function([row for _id, row, _a in predictions_rows])
    tp = fp = fn = tn = 0
    structural_tp = structural_total = 0
    for (document_id, _row, is_anomaly), score in zip(predictions_rows, scores, strict=False):
        flagged = float(score) < threshold
        if is_anomaly and flagged:
            tp += 1
        elif is_anomaly and not flagged:
            fn += 1
        elif not is_anomaly and flagged:
            fp += 1
        else:
            tn += 1
        truth = truths.get(document_id, {})
        if truth.get("tampered") or truth.get("metadata_anomaly") or truth.get("quality_tier") == "unreadable":
            structural_total += 1
            if flagged:
                structural_tp += 1

    healthy_total = tp + fp + fn + tn
    fpr = fp / (fp + tn) if fp + tn else 0.0
    result = prf(tp, fp, fn)
    result.update(
        {
            "threshold": round(float(threshold), 4),
            "documents": healthy_total,
            "false_positive_rate": round(fpr, 4),
            "structural_recall": round(structural_tp / structural_total, 4) if structural_total else 0.0,
            "structural_documents": structural_total,
            "train_documents": len(train_rows),
            "holdout_documents": len(holdout_rows),
        }
    )

    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    try:
        import joblib

        joblib.dump(
            {"model": model, "threshold": float(threshold), "features": FEATURE_NAMES},
            MODEL_PATH,
        )
        result["model_path"] = str(MODEL_PATH.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except Exception as exc:  # pragma: no cover
        result["model_path"] = None
        result["model_error"] = f"{type(exc).__name__}: {exc}"
    return result


def main() -> int:
    result = train_and_evaluate()
    print(
        f"Anomaly model: P={result['precision']:.3f} R={result['recall']:.3f} "
        f"FPR={result['false_positive_rate']:.3f} on {result['documents']} documents "
        f"(train={result['train_documents']}, holdout={result['holdout_documents']})"
    )
    print(f"Structural-signal recall: {result['structural_recall']:.3f} "
          f"of {result['structural_documents']} documents")
    return 0


if __name__ == "__main__":
    sys.exit(main())
