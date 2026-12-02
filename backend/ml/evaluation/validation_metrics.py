#!/usr/bin/env python
"""Findings precision/recall per seeded scenario (WARNING and CRITICAL only)."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from compliance.engine import evaluate_rules  # noqa: E402
from compliance.findings import findings_from_outcomes  # noqa: E402
from compliance.rule_loader import load_rule_specs, rules_effective_on  # noqa: E402
from validation.validation_pipeline import run_validation  # noqa: E402

from ml.evaluation.eval_support import build_bundles, load_index, load_predictions  # noqa: E402
from ml.evaluation.metrics import prf  # noqa: E402


def evaluate(index: dict | None = None, predictions: dict[str, dict] | None = None) -> dict:
    index = index or load_index()
    predictions = predictions if predictions is not None else load_predictions()
    bundles = build_bundles(index, predictions)
    specs = load_rule_specs()
    reference = index["reference_date"]
    from datetime import date

    reference_date = date.fromisoformat(reference)
    tp = fp = fn = 0
    per_scenario: dict[str, dict[str, int]] = {}
    per_check: dict[str, dict[str, int]] = {}
    for application in index["applications"]:
        application_id = application["application_id"]
        expected = set(application.get("expected_findings", []))
        drafts = run_validation(bundles[application_id])
        outcomes = evaluate_rules(
            bundles[application_id],
            rules_effective_on(specs, reference_date, application["application_type"]),
            on_date=reference_date,
        )
        drafts = [*drafts, *findings_from_outcomes(outcomes)]
        predicted = {
            draft.check_id
            for draft in drafts
            if draft.severity in ("WARNING", "CRITICAL")
        }
        scenario = application["scenario"]
        bucket = per_scenario.setdefault(scenario, {"tp": 0, "fp": 0, "fn": 0})
        bucket["tp"] += len(expected & predicted)
        bucket["fp"] += len(predicted - expected)
        bucket["fn"] += len(expected - predicted)
        tp += len(expected & predicted)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
        for check in predicted | expected:
            entry = per_check.setdefault(check, {"tp": 0, "fp": 0, "fn": 0})
            if check in predicted and check in expected:
                entry["tp"] += 1
            elif check in predicted:
                entry["fp"] += 1
            else:
                entry["fn"] += 1
    overall = prf(tp, fp, fn)
    overall["applications"] = len(index["applications"])
    return {
        "overall": overall,
        "per_scenario": {
            scenario: prf(values["tp"], values["fp"], values["fn"])
            for scenario, values in sorted(per_scenario.items())
        },
        "per_check": {
            check: prf(values["tp"], values["fp"], values["fn"])
            for check, values in sorted(per_check.items())
        },
    }


def main() -> int:
    result = evaluate()
    overall = result["overall"]
    print(
        f"Validation findings: P={overall['precision']:.3f} R={overall['recall']:.3f} "
        f"F1={overall['f1']:.3f} over {overall['applications']} applications"
    )
    for scenario, values in result["per_scenario"].items():
        print(f"  {scenario:<26} P={values['precision']:.2f} R={values['recall']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
