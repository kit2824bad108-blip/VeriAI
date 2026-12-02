from __future__ import annotations

import re

from document_ai.types import TextLine

# Weighted keyword evidence. Multi-word phrases are stronger evidence than single words.
KEYWORDS: dict[str, dict[str, float]] = {
    "FIRE_SAFETY_CERT": {
        "fire safety": 3.0,
        "fire noc": 3.0,
        "fire certificate": 3.0,
        "no objection certificate": 2.0,
        "fire fighting": 2.0,
        "fire extinguisher": 1.5,
        "national building code": 2.0,
        "provisional fire": 2.5,
        "fire service": 1.5,
    },
    "FACULTY_RECORD": {
        "faculty": 2.0,
        "teaching staff": 3.0,
        "professor": 1.5,
        "associate professor": 2.0,
        "assistant professor": 2.0,
        "student faculty ratio": 3.0,
        "designation": 1.5,
        "faculty strength": 2.5,
        "department of": 0.5,
    },
    "BUILDING_RECORD": {
        "built up area": 3.0,
        "built-up area": 3.0,
        "carpet area": 2.5,
        "floor plan": 3.0,
        "building plan": 3.0,
        "sanctioned plan": 2.5,
        "structural": 1.5,
        "square meter": 1.5,
        "sq m": 1.5,
        "storey": 1.5,
    },
    "AFFIDAVIT": {
        "affidavit": 4.0,
        "solemnly affirm": 3.5,
        "deponent": 3.0,
        "notary": 2.0,
        "sworn": 2.0,
        "oath": 1.5,
        "before me": 1.0,
    },
    "FINANCIAL_RECORD": {
        "balance sheet": 3.5,
        "audited": 2.5,
        "bank statement": 3.0,
        "fixed deposit": 2.5,
        "financial year": 2.0,
        "chartered accountant": 3.0,
        "income and expenditure": 3.0,
        "net worth": 2.0,
        "solvency": 2.5,
    },
    "INFRASTRUCTURE_CERT": {
        "infrastructure": 2.5,
        "laboratory": 1.5,
        "workshop": 1.5,
        "library": 1.5,
        "computer centre": 2.0,
        "classroom": 1.5,
        "equipment": 1.0,
        "facilities": 1.0,
        "students intake": 2.0,
        "sanctioned intake": 2.0,
    },
    "INSTITUTIONAL_REGISTRATION": {
        "certificate of registration": 4.0,
        "registrar of societies": 3.5,
        "society registration": 3.5,
        "incorporation": 2.5,
        "registered under": 2.0,
        "trust deed": 2.5,
        "pan": 1.0,
        "registration number": 1.5,
    },
}

MIN_EVIDENCE = 3.0


def _score_text(text: str) -> dict[str, float]:
    lowered = text.lower()
    scores: dict[str, float] = {}
    for category, keywords in KEYWORDS.items():
        score = 0.0
        for keyword, weight in keywords.items():
            occurrences = len(re.findall(re.escape(keyword), lowered))
            if occurrences:
                score += weight * min(occurrences, 3)
        if score:
            scores[category] = round(score, 3)
    return scores


def classify(text: str, lines: list[TextLine] | None = None) -> tuple[str, float, dict[str, float]]:
    """Return (category, confidence, per-category scores).

    Confidence is the relative dominance of the best category among observed
    evidence, which is honest about ambiguity: two competing categories lower it.
    """
    scores = _score_text(text)
    if not scores:
        return "OTHER", 0.30, {}

    ordered = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    best_category, best_score = ordered[0]
    if best_score < MIN_EVIDENCE:
        confidence = round(min(0.45, 0.30 + best_score / 20), 3)
        return "OTHER", confidence, scores

    runner_up = ordered[1][1] if len(ordered) > 1 else 0.0
    dominance = best_score / (best_score + runner_up) if best_score + runner_up else 0.0
    confidence = round(min(0.97, max(0.35, 0.45 + 0.52 * dominance)), 3)

    # A short document with an affidavit stamp is almost never anything else.
    if lines and len(lines) <= 25 and "affidavit" in text.lower() and best_category != "AFFIDAVIT":
        scores["AFFIDAVIT"] = scores.get("AFFIDAVIT", 0) + 3.0
        best_category = "AFFIDAVIT"

    return best_category, confidence, scores
