from __future__ import annotations

from validation.types import FindingDraft


class MissingEvidenceError(ValueError):
    pass


def ensure_evidence(drafts: list[FindingDraft]) -> list[FindingDraft]:
    """Every finding must point at something a reviewer can open.

    Explicit absence (a required document that is missing) is represented by an
    EvidencePointer with page=0 and descriptive text, so it is still auditable.
    """
    for draft in drafts:
        if not draft.evidence:
            raise MissingEvidenceError(
                f"Finding '{draft.check_id}' has no evidence; findings without evidence are bugs"
            )
        for pointer in draft.evidence:
            if pointer.page < 0:
                raise MissingEvidenceError(
                    f"Finding '{draft.check_id}' has an invalid page number ({pointer.page})"
                )
            if not pointer.extracted_text.strip():
                raise MissingEvidenceError(
                    f"Finding '{draft.check_id}' has an evidence pointer with no extracted text"
                )
    return drafts
