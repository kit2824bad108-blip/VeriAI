# AI / ML methodology

Everything runs locally on CPU with open-source components. No cloud OCR, no LLM, no PyTorch.

## Document pipeline (`backend/document_ai`)

1. **Load** with PyMuPDF; encrypted or malformed files fail the job with a recorded reason.
2. **Text layer first.** Words are grouped by PyMuPDF `(block, line)` so each line keeps a page and
   a normalized bounding box. `has_text_layer` requires ≥40 characters per page.
3. **Scanned path** (no text layer): render at 300 DPI → grayscale → downscale to a 2000 px working
   maximum → deskew (min-area rectangle, only for 0.3°–15°) → 3×3 median → CLAHE → RapidOCR.
   The resolution cap is a deliberate cost/accuracy trade-off; it is why OCR cost is ~2 s/page here
   instead of ~77 s/page when non-local means denoising was applied to a 10k-pixel image.
4. **Classification** is heuristic: weighted keyword evidence per category plus a short-document
   affidavit rule. Confidence is the dominance of the best category over the runner-up, so two
   plausible categories produce a lower score. `OTHER` is returned when evidence is under threshold.
5. **Extraction** uses regexes over lines for certificate numbers, institution names, faculty counts
   and dates. Dates are normalized to ISO and classified as issue/expiry using context from the same
   line and the line above, with OCR-normalized matching (`ValidUpTo`, `lssue`). Every candidate
   carries page, bbox, text, extractor name, confidence and `extraction_version`.
6. **Hashing** stores a perceptual hash of page 1 for near-duplicate comparison.

## Validation (`backend/validation`)

| Check | Method | Source |
| --- | --- | --- |
| institution name mismatch | RapidFuzz token-set ratio vs registered name, threshold 90 | OCR |
| expiry before issue / conflicting certificate dates | parsed dates | OCR |
| faculty count mismatch | FACULTY_RECORD vs INFRASTRUCTURE_CERT | OCR |
| missing expected fields | per-category field expectations | OCR |
| exact duplicate | SHA-256 groups within an application | MODEL |
| near duplicate | pHash distance ≤6 **and** text similarity ≥88/100 | MODEL |
| metadata anomaly | modification before creation, future creation date, producer/creator inconsistency | MODEL |
| image tamper signal | error-level analysis on the embedded raster, threshold 0.05 | MODEL |
| structured anomaly | Isolation Forest over 14 per-document features | MODEL |
| low readability | OCR confidence <0.55 or no fields on a scan | OCR |

Page hashes alone are not used for near-duplicates: templated certificates collide (different
categories scored distance 0–2 in measurement), so text similarity is required as well.

**Anomaly model.** 14 features: page count, field count, log text length, OCR confidence, four field
presence flags, days-to-expiry, metadata flag count, duplicate count, name similarity, scanned flag,
minimum pHash distance. Trained on documents from the `valid` scenario only; the decision threshold
is the 5th percentile of a held-out healthy slice, which fixes the accepted false-positive budget
before measurement. The baseline is weak (see `testing_report.md`) and is reported as such.

## Compliance (`backend/compliance`)

Rules are JSON files grouped by domain, validated on load (required fields, supported logic type,
severity, semver, effective dates, and `threshold_basis` for every threshold rule). Six logic types:
`required_document`, `document_validity`, `required_field`, `minimum_value`, `cross_document_match`,
`dates_ordered`.

Evaluation is pure: an `EvidenceBundle` in, `RuleOutcome`s out. The API adapter persists results and
converts failures into `source=RULE` findings that cite rule key and version. Thresholds are seeded
placeholders (e.g. faculty minimum 12) explicitly marked "not an official norm".

## Evaluation protocol (`backend/ml/evaluation`)

1. `datasets/synthetic/generate.py` builds 400 documents across 57 applications and nine scenario
   families, with per-document and per-application ground truth, including reference text for CER.
2. `build_predictions.py` runs the real pipeline once over the corpus and caches results by document
   sha256; every metric script reads that cache.
3. Each script prints a table and returns structured results; `run_all.py` writes
   `docs/testing_report.md`.
4. Metrics: OCR CER per quality tier, strict field P/R/F1 by source, classification accuracy and
   macro-F1, duplicate P/R, anomaly P/R/FPR with the threshold's provenance, rule-level accuracy with
   evidence coverage, and seconds per document.

## Honest limits

- Synthetic-only corpus, including synthetic degradations; real scanner and phone artefacts are not
  represented.
- Compliance accuracy is a regression guard for deterministic rules, not a claim of legal validity.
- Tamper detection is a heuristic that did not detect the seeded splice; recall is reported as 0.
- Anomaly detection has low recall on seeded defects because most defects are cross-document, while
  the model scores documents individually.
- Signature verification is absent by design: a present signature is reported as unverified, and
  absence is reported as absence.
