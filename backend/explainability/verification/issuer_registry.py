from __future__ import annotations

import json
from pathlib import Path

REGISTRY_PATH = Path(__file__).resolve().parent / "issuer_registry.json"


def load_registry() -> dict:
    if not REGISTRY_PATH.exists():
        return {"issuers": []}
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def lookup_issuer(payload: str) -> dict | None:
    """Match an issuer code embedded in a QR payload (e.g. 'VERIAI|FSC/2025/1|FIRE-PUNE')."""
    parts = [part.strip() for part in payload.replace("\n", "|").split("|")]
    registry = load_registry()
    for issuer in registry.get("issuers", []):
        if issuer["code"] in parts:
            return issuer
    return None
