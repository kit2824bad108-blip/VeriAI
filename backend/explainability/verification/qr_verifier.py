from __future__ import annotations

from pathlib import Path

from explainability.verification.issuer_registry import lookup_issuer


def decode_qr(path: str | Path, *, is_image: bool = False, max_pages: int = 2) -> list[str]:
    import cv2
    from document_ai.preprocessing.image_ops import load_image, render_pdf_page

    detector = cv2.QRCodeDetector()
    payloads: list[str] = []
    sources = [load_image(path)] if is_image else []
    if not is_image:
        try:
            with __import__("pymupdf").open(path) as document:
                pages = min(document.page_count, max_pages)
            for index in range(pages):
                sources.append(render_pdf_page(path, index, dpi=200))
        except Exception:
            return []
    for image in sources:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        try:
            value, _points, _straight = detector.detectAndDecode(gray)
        except cv2.error:
            continue
        if value and value.strip():
            payloads.append(value.strip())
    return payloads


def qr_status(payloads: list[str]) -> tuple[str, str]:
    """Return (status, notice). Never returns an 'authentic' verdict."""
    if not payloads:
        return (
            "no_qr_found",
            "No QR code was decoded from this document. Any QR code found would be recorded as a "
            "claim requiring issuer confirmation, never as proof of authenticity.",
        )
    registry = lookup_issuer(payloads[0])
    if registry is None:
        return (
            "issuer_unknown",
            "A QR code was decoded but its issuer is not in the local registry. "
            "QR content is a claim, not proof of authenticity; it requires issuer confirmation.",
        )
    return (
        "requires_issuer_confirmation",
        f"QR payload names issuer '{registry['name']}'. This is recorded as an unverified claim; "
        "authenticity requires confirmation from that issuer through an authorized channel.",
    )
