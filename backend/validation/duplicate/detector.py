from __future__ import annotations

import imagehash
from rapidfuzz import fuzz

from validation.types import EvidenceBundle, EvidencePointer, FindingDraft

# Page hashes of text documents are dominated by layout, so two different
# certificates can collide. A near-duplicate therefore needs both a close hash
# and near-identical extracted text.
NEAR_DUPLICATE_DISTANCE = 6
NEAR_DUPLICATE_TEXT_SIMILARITY = 88.0


def _document_pointer(document, text: str) -> EvidencePointer:
    return EvidencePointer(
        document_id=document.document_id,
        page=1,
        bbox=None,
        extracted_text=text,
        source="MODEL",
        locator="sha256" if "SHA-256" in text else "phash",
    )


def detect_duplicates(bundle: EvidenceBundle) -> list[FindingDraft]:
    findings: list[FindingDraft] = []

    by_hash: dict[str, list] = {}
    for document in bundle.documents:
        if document.sha256:
            by_hash.setdefault(document.sha256, []).append(document)
    for digest, documents in by_hash.items():
        if len(documents) < 2:
            continue
        findings.append(
            FindingDraft(
                check_id="duplicate.exact",
                title="Identical documents uploaded more than once",
                description=(
                    f"{len(documents)} documents are byte-identical (SHA-256 {digest[:16]}…). "
                    "One of them is likely a mis-upload or a padded document pack."
                ),
                severity="CRITICAL",
                source="MODEL",
                document_id=documents[0].document_id,
                evidence=[
                    _document_pointer(document, f"SHA-256: {digest}") for document in documents
                ],
                details={"sha256": digest, "document_ids": [d.document_id for d in documents]},
            )
        )

    seen_pairs: set[tuple] = set()
    for index, left in enumerate(bundle.documents):
        for right in bundle.documents[index + 1 :]:
            if not left.phash or not right.phash or left.sha256 == right.sha256:
                continue
            try:
                # imagehash subtraction returns a numpy integer; cast so findings can be
                # persisted into a JSON column.
                distance = int(
                    imagehash.hex_to_hash(left.phash) - imagehash.hex_to_hash(right.phash)
                )
            except (ValueError, TypeError):
                continue
            if distance > NEAR_DUPLICATE_DISTANCE:
                continue
            if not left.text.strip() or not right.text.strip():
                continue
            similarity = fuzz.token_set_ratio(left.text, right.text)
            if similarity < NEAR_DUPLICATE_TEXT_SIMILARITY:
                continue
            key = tuple(sorted((str(left.document_id), str(right.document_id))))
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            findings.append(
                FindingDraft(
                    check_id="duplicate.near",
                    title="Documents look visually re-used",
                    description=(
                        f"Two documents differ byte-wise but their page images are nearly identical "
                        f"(perceptual hash distance {distance}, text similarity {similarity:.0f}/100). "
                        "This can indicate a re-scanned or lightly modified copy of the same source "
                        "document."
                    ),
                    severity="WARNING",
                    source="MODEL",
                    document_id=left.document_id,
                    model_confidence=round(max(0.0, 1 - float(distance) / 64), 4),
                    evidence=[
                        _document_pointer(left, f"Perceptual hash {left.phash}"),
                        _document_pointer(right, f"Perceptual hash {right.phash}"),
                    ],
                    details={
                        "distance": distance,
                        "threshold": NEAR_DUPLICATE_DISTANCE,
                        "text_similarity": round(similarity, 1),
                    },
                )
            )
    return findings
