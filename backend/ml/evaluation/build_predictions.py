#!/usr/bin/env python
"""Run the real document pipeline over the synthetic corpus once and cache results.

Every metric script reads this cache, so metrics are computed on measured pipeline
output rather than re-running OCR per script. Re-running is resumable by sha256.

Usage:
    python -m ml.evaluation.build_predictions --limit 40
    python -m ml.evaluation.build_predictions --force
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from document_ai.pipeline import process_document  # noqa: E402

from ml.evaluation.eval_support import load_index  # noqa: E402

CACHE_PATH = PROJECT_ROOT / "datasets" / "processed" / "pipeline_predictions.json"


def _load_cache() -> dict:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    return {"generated_at": None, "documents": {}}


def _save_cache(cache: dict) -> None:
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(cache, indent=1), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="Process at most N documents")
    parser.add_argument("--force", action="store_true", help="Ignore cached results")
    args = parser.parse_args()

    index = load_index()
    cache = _load_cache()
    entries: dict[str, dict] = cache.setdefault("documents", {})
    pending = [
        document
        for document in index["documents"]
        if args.force
        or document["document_id"] not in entries
        or entries[document["document_id"]].get("sha256") != document["sha256"]
    ]
    if args.limit:
        pending = pending[: args.limit]

    total = len(pending)
    print(f"Processing {total} document(s) ({len(entries)} cached)")
    started_all = time.perf_counter()
    for position, truth in enumerate(pending, start=1):
        path = PROJECT_ROOT / truth["file"]
        started = time.perf_counter()
        result = process_document(str(path))
        seconds = round(time.perf_counter() - started, 3)
        entries[truth["document_id"]] = {
            "document_id": truth["document_id"],
            "sha256": truth["sha256"],
            "quality_tier": truth["quality_tier"],
            "category_truth": truth["category"],
            "detected_category": result.detected_category,
            "classification_confidence": result.classification_confidence,
            "classification_scores": result.classification_scores,
            "page_count": result.page_count,
            "has_text_layer": result.has_text_layer,
            "ocr_confidence": result.ocr_confidence,
            "ocr_pages": result.ocr_pages,
            "phash": result.phash,
            "pdf_metadata": result.pdf_metadata,
            "text": result.text,
            "fields": [
                {
                    "field_name": field.field_name,
                    "value": field.value,
                    "page": field.page,
                    "bbox": field.bbox,
                    "text": field.text,
                    "confidence": field.confidence,
                    "extractor": field.extractor,
                }
                for field in result.fields
            ],
            "error": result.error,
            "seconds": seconds,
        }
        if position % 10 == 0 or position == total:
            _save_cache(cache)
            elapsed = time.perf_counter() - started_all
            print(
                f"  {position}/{total} done "
                f"({elapsed:.0f}s elapsed, {elapsed / position:.2f}s/doc avg)",
                flush=True,
            )

    cache["generated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    cache["document_count"] = len(entries)
    _save_cache(cache)
    total_seconds = time.perf_counter() - started_all
    print(f"Finished {total} document(s) in {total_seconds:.1f}s -> {CACHE_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
