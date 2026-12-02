"""Document intelligence pipeline.

This package is deliberately independent of the API layer: it takes a file path and
returns structured results with page/bbox provenance. Nothing here imports app.*.
"""

from document_ai.pipeline import process_document
from document_ai.types import DocumentResult, FieldCandidate, TextLine

__all__ = ["DocumentResult", "FieldCandidate", "TextLine", "process_document"]
