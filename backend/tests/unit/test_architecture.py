from __future__ import annotations

import ast
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[2]
# reporting/ is an adapter that deliberately reads ORM rows to assemble a PDF.
PURE_PACKAGES = ["document_ai", "validation", "compliance", "explainability", "ml"]


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


@pytest.mark.parametrize("package", PURE_PACKAGES)
def test_pipeline_packages_never_import_the_api_layer(package: str):
    """The AI/validation/compliance layers must stay usable without FastAPI or the DB.

    `reporting` is excluded by design: it renders persisted rows into a PDF.
    """
    offenders = []
    for path in (BACKEND / package).rglob("*.py"):
        for name in _imports(path):
            root = name.split(".")[0]
            if root == "app":
                offenders.append(f"{path.relative_to(BACKEND)} imports {name}")
    assert not offenders, "\n".join(offenders)


def test_pipeline_packages_do_not_import_cloud_or_llm_sdks():
    banned = {"openai", "anthropic", "google", "boto3", "azure", "requests"}
    offenders = []
    for package in PURE_PACKAGES:
        for path in (BACKEND / package).rglob("*.py"):
            for name in _imports(path):
                if name.split(".")[0] in banned:
                    offenders.append(f"{path.relative_to(BACKEND)} imports {name}")
    assert not offenders, "\n".join(offenders)
