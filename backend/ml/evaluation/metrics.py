"""Metric helpers shared by the evaluation scripts (no third-party metric library)."""

from __future__ import annotations

import re
from collections import Counter


def normalize_text(text: str) -> str:
    lowered = (text or "").lower()
    lowered = re.sub(r"[^a-z0-9 ]+", " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip()


def character_error_rate(reference: str, hypothesis: str) -> float:
    from rapidfuzz.distance import Levenshtein

    ref = normalize_text(reference)
    hyp = normalize_text(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return Levenshtein.distance(ref, hyp) / len(ref)


def prf(true_positives: int, false_positives: int, false_negatives: int) -> dict:
    precision = true_positives / (true_positives + false_positives) if true_positives + false_positives else 0.0
    recall = true_positives / (true_positives + false_negatives) if true_positives + false_negatives else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "tp": true_positives,
        "fp": false_positives,
        "fn": false_negatives,
    }


def macro_f1(pairs: list[tuple[str, str]]) -> tuple[float, dict[str, float]]:
    labels = sorted({label for label, _ in pairs} | {label for _, label in pairs})
    per_label: dict[str, float] = {}
    for label in labels:
        tp = sum(1 for truth, predicted in pairs if truth == label and predicted == label)
        fp = sum(1 for truth, predicted in pairs if truth != label and predicted == label)
        fn = sum(1 for truth, predicted in pairs if truth == label and predicted != label)
        per_label[label] = prf(tp, fp, fn)["f1"]
    return (round(sum(per_label.values()) / len(labels), 4) if labels else 0.0, per_label)


def confusion(pairs: list[tuple[str, str]]) -> dict[str, dict[str, int]]:
    table: dict[str, Counter] = {}
    for truth, predicted in pairs:
        table.setdefault(truth, Counter())[predicted] += 1
    return {truth: dict(counts) for truth, counts in sorted(table.items())}


def mean(values: list[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def median(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[middle], 4)
    return round((ordered[middle - 1] + ordered[middle]) / 2, 4)
