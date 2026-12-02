from __future__ import annotations

import logging
from datetime import date, datetime
from pathlib import Path

import numpy as np

from validation.anomaly.features import FEATURE_NAMES, features_for_document
from validation.types import EvidenceBundle, EvidencePointer, FindingDraft

logger = logging.getLogger("veriai.validation.anomaly")

MODEL_PATH = Path(__file__).resolve().parents[2] / "ml" / "models" / "anomaly_iforest.joblib"
# Measured on the synthetic corpus: clean 300 DPI scans score ≤ 0.013, so this
# threshold sits ~4x above the observed baseline. It did not fire on the seeded
# splice (scores 0.007), which is reported as a measured detection gap rather
# than tuned away by lowering the threshold into false-positive territory.
ELA_THRESHOLD = 0.05


def _metadata_date(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).removeprefix("D:").strip()
    for fmt, size in (("%Y%m%d%H%M%S", 14), ("%Y%m%d%H%M", 12), ("%Y%m%d", 8)):
        try:
            return datetime.strptime(text[:size], fmt)
        except ValueError:
            continue
    return None


def metadata_findings(bundle: EvidenceBundle) -> list[FindingDraft]:
    """Deterministic metadata heuristics. Not proof of tampering, only an inconsistency."""
    findings: list[FindingDraft] = []
    for document in bundle.documents:
        metadata = document.pdf_metadata or {}
        problems: list[str] = []
        creation = _metadata_date(metadata.get("creationDate"))
        modified = _metadata_date(metadata.get("modDate"))
        if creation and modified and modified < creation:
            problems.append(
                f"modification date {modified.isoformat()} precedes creation date {creation.isoformat()}"
            )
        if creation and creation.date() > date.today():
            problems.append(f"creation date {creation.date().isoformat()} is in the future")
        producer = str(metadata.get("producer", "")).strip()
        creator = str(metadata.get("creator", "")).strip()
        if creator and not producer:
            problems.append("creator is set but producer is empty")
        if producer.lower().startswith("adobe acrobat 8") and "word" in creator.lower():
            problems.append(f"producer '{producer}' is inconsistent with creator '{creator}'")
        if not problems:
            continue
        findings.append(
            FindingDraft(
                check_id="metadata.anomaly",
                title="Document metadata is internally inconsistent",
                description="; ".join(problems).capitalize() + ".",
                severity="WARNING",
                source="MODEL",
                document_id=document.document_id,
                model_confidence=0.6,
                evidence=[
                    EvidencePointer(
                        document_id=document.document_id,
                        page=1,
                        bbox=None,
                        extracted_text="PDF metadata: "
                        + ", ".join(
                            f"{key}={metadata.get(key)}"
                            for key in ("producer", "creator", "creationDate", "modDate")
                            if metadata.get(key)
                        ),
                        source="MODEL",
                        confidence=0.6,
                        locator="pdf_metadata",
                    )
                ],
                details={"problems": problems, "metadata": metadata},
            )
        )
    return findings


def _native_scan_image(path: str | Path):
    """Extract the embedded raster of a scanned PDF at its native resolution.

    Rendering the page resamples the JPEG grid and destroys the compression
    artefacts ELA depends on, so the embedded image is preferred.
    """
    import cv2
    import numpy as np
    import pymupdf
    from document_ai.preprocessing.image_ops import load_image, render_pdf_page

    if str(path).lower().endswith((".png", ".jpg", ".jpeg")):
        return load_image(path)
    try:
        best = None
        with pymupdf.open(path) as document:
            for page in document:
                for image_info in page.get_images(full=True):
                    extracted = document.extract_image(image_info[0])
                    data = extracted.get("image")
                    if not data:
                        continue
                    candidate = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                    if candidate is not None and (
                        best is None or candidate.size > best.size
                    ):
                        best = candidate
        if best is not None:
            return best
    except Exception:  # pragma: no cover - fall back to a render
        logger.exception("Native image extraction failed for %s", path)
    return render_pdf_page(path, 0, dpi=200)


def ela_score(path: str | Path) -> float | None:
    """Error-level-analysis style heuristic: re-compress and measure regional error.

    This is a signal, not forensic proof; it is reported with MODEL source and a
    confidence value, never as an authenticity verdict.
    """
    import cv2

    try:
        image = _native_scan_image(path)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        success, encoded = cv2.imencode(".jpg", gray, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
        if not success:
            return None
        recompressed = cv2.imdecode(encoded, cv2.IMREAD_GRAYSCALE)
        difference = cv2.absdiff(gray, recompressed).astype(np.float32)
        block = 16
        height, width = difference.shape
        height, width = height - height % block, width - width % block
        if height < block or width < block:
            return None
        blocks = difference[:height, :width].reshape(height // block, block, width // block, block)
        means = blocks.mean(axis=(1, 3))
        # Compare the most suspicious block with the page median: a uniformly
        # compressed page has a low ratio everywhere, an edited region stands out.
        baseline = float(np.median(means)) + 1e-6
        return float((means.max() / 255.0) * min(3.0, means.max() / baseline) / 3.0)
    except Exception:  # pragma: no cover - heuristic must not break validation
        logger.exception("ELA analysis failed for %s", path)
        return None


def tamper_findings(bundle: EvidenceBundle) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    for document in bundle.documents:
        if document.has_text_layer or not document.stored_path:
            continue
        score = ela_score(document.stored_path)
        if score is None or score < ELA_THRESHOLD:
            continue
        findings.append(
            FindingDraft(
                check_id="metadata.image_tamper",
                title="Image shows irregular compression patterns",
                description=(
                    f"Error-level analysis found a regional re-compression signature "
                    f"(score {score:.2f}, threshold {ELA_THRESHOLD:.2f}). This is a heuristic "
                    "signal that a region may have been edited; it is not proof of forgery."
                ),
                severity="WARNING",
                source="MODEL",
                document_id=document.document_id,
                model_confidence=round(min(0.85, 0.4 + float(score)), 3),
                evidence=[
                    EvidencePointer(
                        document_id=document.document_id,
                        page=1,
                        bbox=None,
                        extracted_text=f"Error-level analysis score {score:.3f} (threshold {ELA_THRESHOLD})",
                        source="MODEL",
                        confidence=round(min(0.85, 0.4 + score), 3),
                        locator="ela",
                    )
                ],
                details={"ela_score": round(float(score), 4), "threshold": ELA_THRESHOLD},
            )
        )
    return findings


def load_model():
    if not MODEL_PATH.exists():
        return None
    try:
        import joblib

        payload = joblib.load(MODEL_PATH)
        if isinstance(payload, dict) and payload.get("features") == FEATURE_NAMES:
            return payload
    except Exception:  # pragma: no cover
        logger.exception("Failed to load anomaly model")
    return None


def anomaly_findings(bundle: EvidenceBundle) -> list[FindingDraft]:
    payload = load_model()
    if payload is None or not bundle.documents:
        return []
    model = payload["model"]
    threshold = float(payload.get("threshold", 0.0))
    rows = [features_for_document(document, bundle) for document in bundle.documents]
    try:
        scores = model.decision_function(rows)
    except Exception:  # pragma: no cover
        logger.exception("Anomaly scoring failed")
        return []
    findings: list[FindingDraft] = []
    for document, features, score in zip(bundle.documents, rows, scores, strict=False):
        if float(score) >= threshold:
            continue
        contributing = sorted(
            zip(FEATURE_NAMES, features, strict=False), key=lambda item: abs(item[1]), reverse=True
        )[:4]
        findings.append(
            FindingDraft(
                check_id="anomaly.structured",
                title="Document deviates from the learned baseline",
                description=(
                    "The structured profile of this document (fields, dates, metadata and layout "
                    f"signals) is unusual compared with the trained baseline (score {score:.3f}, "
                    f"decision threshold {threshold:.3f}). Review the document before relying on it."
                ),
                severity="WARNING",
                source="MODEL",
                document_id=document.document_id,
                model_confidence=round(min(0.95, max(0.3, 0.5 - float(score))), 3),
                evidence=[
                    EvidencePointer(
                        document_id=document.document_id,
                        page=1,
                        bbox=None,
                        extracted_text="Structured features: "
                        + ", ".join(f"{name}={value:g}" for name, value in contributing),
                        source="MODEL",
                        confidence=0.5,
                        locator="features",
                    )
                ],
                details={
                    "score": round(float(score), 4),
                    "threshold": round(threshold, 4),
                    "features": dict(zip(FEATURE_NAMES, features, strict=False)),
                },
            )
        )
    return findings


def readability_findings(bundle: EvidenceBundle) -> list[FindingDraft]:
    findings: list[FindingDraft] = []
    for document in bundle.documents:
        if document.has_text_layer or document.ocr_confidence is None:
            continue
        if document.ocr_confidence >= 0.55 and document.fields:
            continue
        findings.append(
            FindingDraft(
                check_id="ocr.low_readability",
                title="Scanned document is hard to read",
                description=(
                    f"OCR mean confidence is {document.ocr_confidence:.2f}"
                    + (" and no fields were extracted." if not document.fields else ".")
                    + " Ask the institution for a clearer scan if the missing data matters."
                ),
                severity="WARNING",
                source="OCR",
                document_id=document.document_id,
                evidence=[
                    EvidencePointer(
                        document_id=document.document_id,
                        page=1,
                        bbox=None,
                        extracted_text="OCR mean confidence "
                        f"{document.ocr_confidence:.3f}; extracted characters {len(document.text)}",
                        source="OCR",
                        confidence=document.ocr_confidence,
                        locator="ocr_confidence",
                    )
                ],
                details={"ocr_confidence": document.ocr_confidence},
            )
        )
    return findings
