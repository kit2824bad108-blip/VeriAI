from __future__ import annotations

import hashlib
import re
import uuid
from pathlib import Path
from typing import BinaryIO

from app.config import settings
from app.core.errors import ValidationError

_MAGIC = {
    b"%PDF": ("application/pdf", ".pdf"),
    b"\x89PNG\r\n\x1a\n": ("image/png", ".png"),
    b"\xff\xd8\xff": ("image/jpeg", ".jpg"),
}


def sniff_mime(head: bytes) -> tuple[str, str] | None:
    for magic, value in _MAGIC.items():
        if head.startswith(magic):
            return value
    return None


def safe_filename(name: str) -> str:
    """Keep a display name only; never used to build a path."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name or "document").name)
    return cleaned[-120:] or "document"


def _resolve_within(root: Path, *parts: object) -> Path:
    root = root.resolve()
    candidate = root.joinpath(*[str(p) for p in parts]).resolve()
    if root != candidate and root not in candidate.parents:
        raise ValidationError("Resolved storage path escapes the storage root", code="unsafe_path")
    return candidate


def upload_path(application_id: int, document_id: int, extension: str) -> Path:
    return _resolve_within(settings.uploads_dir, application_id, document_id, f"original{extension}")


def processed_path(document_id: int, *parts: object) -> Path:
    return _resolve_within(settings.processed_dir, document_id, *parts)


def report_path(application_id: int, filename: str) -> Path:
    return _resolve_within(settings.reports_dir, application_id, safe_filename(filename))


def write_stream(source: BinaryIO, destination: Path, *, max_bytes: int) -> tuple[int, str]:
    """Stream an upload to disk, enforcing the size cap and returning size + sha256."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    tmp = destination.with_suffix(destination.suffix + f".{uuid.uuid4().hex}.part")
    try:
        with tmp.open("wb") as handle:
            while True:
                chunk = source.read(1024 * 256)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise ValidationError(
                        f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit",
                        code="file_too_large",
                        status_code=413,
                    )
                digest.update(chunk)
                handle.write(chunk)
        if size == 0:
            raise ValidationError("Uploaded file is empty", code="empty_file")
        tmp.replace(destination)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise
    return size, digest.hexdigest()


def remove_tree(path: Path) -> None:
    if path.is_dir():
        for child in sorted(path.rglob("*"), reverse=True):
            if child.is_file():
                child.unlink(missing_ok=True)
            elif child.is_dir():
                child.rmdir()
        path.rmdir()
