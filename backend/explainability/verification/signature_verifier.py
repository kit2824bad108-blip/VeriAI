from __future__ import annotations

from pathlib import Path


def signature_status(path: str | Path) -> tuple[str, str]:
    """Detect signature dictionaries without claiming verification.

    Offline verification of PDF/PAdES signatures requires trust anchors and a
    validator that this stack does not include, so a present signature is reported
    as present-but-unverified rather than valid.
    """
    path = Path(path)
    if path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        return (
            "not_applicable",
            "Image documents cannot carry a digital signature; no signature is expected.",
        )
    try:
        head = path.read_bytes()
    except OSError:
        return "unreadable", "The stored file could not be read for signature inspection."
    has_signature = b"/ByteRange" in head and b"/Sig" in head
    if has_signature:
        return (
            "present_unverified",
            "A PDF signature dictionary is present but was not cryptographically validated. "
            "Treat the signature as unverified and confirm with the issuer.",
        )
    return (
        "absent",
        "No digital signature dictionary was found in this PDF. Absence is reported; "
        "it is not treated as evidence of tampering.",
    )
