#!/usr/bin/env python
"""Rule-level accuracy of the compliance engine against seeded scenarios.

Rules are deterministic, so 1.00 is a regression guard rather than evidence of
model quality. Ground-truth fields are used here to isolate rule logic from OCR.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from compliance.engine import evaluate_rules  # noqa: E402
from compliance.rule_loader import load_rule_specs, rules_effective_on  # noqa: E402

from ml.evaluation.eval_support import build_bundles, load_index  # noqa: E402


def evaluate(index: dict | None = None) -> dict:
    index = index or load_index()
    specs = load_rule_specs()
    bundles = build_bundles(index, {}, use_truth_fields=True)
    reference = date.fromisoformat(index["reference_date"])
    per_rule: dict[str, dict[str, int]] = {}
    failures_with_evidence = 0
    failures_total = 0
    tp = fp = fn = 0

    for application in index["applications"]:
        application_id = application["application_id"]
        expected_failures = {
            check.removeprefix("compliance.")
            for check in application.get("expected_findings", [])
            if check.startswith("compliance.")
        }
        applicable = rules_effective_on(specs, reference, application["application_type"])
        outcomes = evaluate_rules(bundles[application_id], applicable, on_date=reference)
        predicted_failures = {outcome.rule_key for outcome in outcomes if outcome.status == "FAIL"}
        tp += len(expected_failures & predicted_failures)
        fp += len(predicted_failures - expected_failures)
        fn += len(expected_failures - predicted_failures)
        for outcome in outcomes:
            entry = per_rule.setdefault(outcome.rule_key, {"correct": 0, "total": 0})
            expected_failed = outcome.rule_key in expected_failures
            entry["total"] += 1
            if (outcome.status == "FAIL") == expected_failed:
                entry["correct"] += 1
            if outcome.status == "FAIL":
                failures_total += 1
                if outcome.evidence:
                    failures_with_evidence += 1

    total_evaluations = sum(entry["total"] for entry in per_rule.values())
    correct_evaluations = sum(entry["correct"] for entry in per_rule.values())
    return {
        "rule_level_accuracy": round(correct_evaluations / total_evaluations, 4)
        if total_evaluations
        else 0.0,
        "rule_evaluations": total_evaluations,
        "fail_precision": round(tp / (tp + fp), 4) if tp + fp else 0.0,
        "fail_recall": round(tp / (tp + fn), 4) if tp + fn else 0.0,
        "failures": failures_total,
        "evidence_coverage": round(failures_with_evidence / failures_total, 4)
        if failures_total
        else 1.0,
        "per_rule": {
            rule_key: {
                "accuracy": round(values["correct"] / values["total"], 4),
                "evaluations": values["total"],
            }
            for rule_key, values in sorted(per_rule.items())
        },
    }


def main() -> int:
    result = evaluate()
    print(
        f"Rule-level accuracy {result['rule_level_accuracy']:.4f} over "
        f"{result['rule_evaluations']} evaluations; evidence coverage "
        f"{result['evidence_coverage']:.3f}"
    )
    for rule_key, values in result["per_rule"].items():
        print(f"  {rule_key:<34}{values['accuracy']:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
