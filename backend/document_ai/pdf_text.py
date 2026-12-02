from __future__ import annotations

from collections import defaultdict
from pathlib import Path

import pymupdf

from document_ai.types import TextLine


def _union_bbox(rects: list[tuple[float, float, float, float]], width: float, height: float) -> dict:
    x0 = min(r[0] for r in rects)
    y0 = min(r[1] for r in rects)
    x1 = max(r[2] for r in rects)
    y1 = max(r[3] for r in rects)
    return {
        "x0": round(max(0.0, x0 / width), 5),
        "y0": round(max(0.0, y0 / height), 5),
        "x1": round(min(1.0, x1 / width), 5),
        "y1": round(min(1.0, y1 / height), 5),
    }


def extract_text_layer(path: str | Path) -> tuple[list[TextLine], dict, int]:
    """Return text lines, PDF metadata and page count.

    Grouping by PyMuPDF's (block, line) preserves visual lines, so each field value
    can point at the exact line rectangle it came from.
    """
    lines: list[TextLine] = []
    with pymupdf.open(path) as document:
        if document.is_encrypted:
            raise ValueError("PDF is encrypted and cannot be read")
        metadata = {str(k): str(v) for k, v in (document.metadata or {}).items() if v}
        metadata["page_count"] = str(document.page_count)
        page_count = document.page_count
        for page_index in range(page_count):
            page = document.load_page(page_index)
            width, height = page.rect.width, page.rect.height
            if width <= 0 or height <= 0:
                continue
            words = page.get_text("words")
            grouped: dict[tuple[int, int], list[tuple]] = defaultdict(list)
            for word in words:
                x0, y0, x1, y1, text, block_no, line_no, _word_no = word[:8]
                if text.strip():
                    grouped[(block_no, line_no)].append((x0, y0, x1, y1, text))
            for key in sorted(grouped):
                items = sorted(grouped[key], key=lambda item: item[0])
                text = " ".join(item[4] for item in items).strip()
                if not text:
                    continue
                lines.append(
                    TextLine(
                        text=text,
                        page=page_index + 1,
                        bbox=_union_bbox([item[:4] for item in items], width, height),
                        confidence=1.0,
                    )
                )
    return lines, metadata, page_count
