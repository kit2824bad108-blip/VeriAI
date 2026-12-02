#!/usr/bin/env python
"""Synthetic document corpus generator for VeriAI.

Produces N documents across the seven categories, embedding nine scenario
families, each with ground-truth JSON. All data is invented; no real institution
or certificate is represented.

Usage:
    python datasets/synthetic/generate.py --count 400 --seed 42

Outputs:
    datasets/raw/<doc_id>.pdf
    datasets/annotations/documents/<doc_id>.json
    datasets/annotations/applications/<app_id>.json
    datasets/annotations/index.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "datasets" / "raw"
ANNOTATIONS_DIR = PROJECT_ROOT / "datasets" / "annotations"
DOC_ANNOTATIONS = ANNOTATIONS_DIR / "documents"
APP_ANNOTATIONS = ANNOTATIONS_DIR / "applications"

REFERENCE_DATE = date(2026, 12, 2)
CATEGORIES = [
    "INSTITUTIONAL_REGISTRATION",
    "FIRE_SAFETY_CERT",
    "FACULTY_RECORD",
    "INFRASTRUCTURE_CERT",
    "BUILDING_RECORD",
    "AFFIDAVIT",
    "FINANCIAL_RECORD",
]

SCENARIOS = [
    "valid",
    "missing_document",
    "expired_certificate",
    "institution_name_mismatch",
    "inconsistent_dates",
    "duplicate_documents",
    "unreadable_scan",
    "suspicious_pdf_metadata",
    "tampered_image",
]

EXPECTED_FINDINGS = {
    "valid": [],
    "missing_document": ["compliance.fire_safety_required"],
    "expired_certificate": ["compliance.fire_safety_current"],
    "institution_name_mismatch": [
        "consistency.institution_name_mismatch",
        "compliance.institution_name_consistent",
    ],
    "inconsistent_dates": [
        "consistency.expiry_before_issue",
        "compliance.infrastructure_dates_ordered",
    ],
    "duplicate_documents": ["duplicate.exact"],
    "unreadable_scan": ["ocr.low_readability", "consistency.missing_fields"],
    "suspicious_pdf_metadata": ["metadata.anomaly"],
    "tampered_image": ["metadata.image_tamper"],
}

INSTITUTIONS = [
    ("Alpha Institute of Technology", "ALPHA-001", "12 College Road, Pune", "Maharashtra"),
    ("Beta College of Engineering", "BETA-002", "44 Station Road, Nashik", "Maharashtra"),
    ("Gamma Institute of Science", "GAMMA-003", "7 University Avenue, Nagpur", "Maharashtra"),
    ("Delta Polytechnic", "DELTA-004", "203 Industrial Estate, Surat", "Gujarat"),
    ("Epsilon Institute of Management", "EPS-005", "9 Residency Road, Bengaluru", "Karnataka"),
    ("Zeta College of Commerce", "ZETA-006", "31 Civil Lines, Jaipur", "Rajasthan"),
]



CATEGORY_KEYWORDS = {
    "INSTITUTIONAL_REGISTRATION": [
        "Registrar of Societies",
        "Registered under the Societies Registration Act",
        "PAN: AAATA1234C",
        "Registration Number: REG/2025/0001",
    ],
    "FIRE_SAFETY_CERT": [
        "No Objection Certificate",
        "Fire Service Department",
        "Fire fighting installation verified under the National Building Code 2016",
        "Fire extinguisher refill records inspected",
    ],
    "FACULTY_RECORD": [
        "Teaching Staff List",
        "Professor 4, Associate Professor 6, Assistant Professor 8",
        "Student Faculty Ratio 1:15",
    ],
    "INFRASTRUCTURE_CERT": [
        "Laboratory and Workshop facilities",
        "Library with 12000 volumes",
        "Computer Centre with 120 systems",
        "Sanctioned intake 360 students",
    ],
    "BUILDING_RECORD": [
        "Sanctioned Plan approved by Municipal Corporation",
        "Built up area 8500 sq m",
        "Floor plan enclosed",
        "Storey G+4",
    ],
    "AFFIDAVIT": [
        "I solemnly affirm that the particulars furnished are true to the best of my knowledge",
        "Deponent: Registrar",
        "Before me, Notary Public",
    ],
    "FINANCIAL_RECORD": [
        "Audited Balance Sheet",
        "Financial Year 2025-26",
        "Chartered Accountant: M/s Rao and Associates",
        "Net worth Rs 4.5 crore",
    ],
}

TITLES = {
    "INSTITUTIONAL_REGISTRATION": "CERTIFICATE OF REGISTRATION",
    "FIRE_SAFETY_CERT": "FIRE SAFETY CERTIFICATE",
    "FACULTY_RECORD": "FACULTY RECORD",
    "INFRASTRUCTURE_CERT": "INFRASTRUCTURE CERTIFICATE",
    "BUILDING_RECORD": "BUILDING RECORD",
    "AFFIDAVIT": "AFFIDAVIT",
    "FINANCIAL_RECORD": "FINANCIAL RECORD",
}

PREFIX = {
    "INSTITUTIONAL_REGISTRATION": "REG",
    "FIRE_SAFETY_CERT": "FSC",
    "FACULTY_RECORD": "FAC",
    "INFRASTRUCTURE_CERT": "INF",
    "BUILDING_RECORD": "BLD",
    "AFFIDAVIT": "AFF",
    "FINANCIAL_RECORD": "FIN",
}


def iso(value: date) -> str:
    return value.isoformat()


def display(value: date) -> str:
    return value.strftime("%d/%m/%Y")


def build_lines(category: str, ctx: dict) -> list[str]:
    lines = [
        TITLES[category],
        f"Name of the Institution: {ctx['institution_name']}",
        f"Address: {ctx['address']}",
        f"Certificate No: {ctx['certificate_number']}",
        f"Date of Issue: {display(ctx['issue_date'])}",
        f"Valid Up To: {display(ctx['expiry_date'])}",
        "",
        *CATEGORY_KEYWORDS[category],
    ]
    if category in ("FACULTY_RECORD", "INFRASTRUCTURE_CERT"):
        lines.append(f"Total Faculty: {ctx['faculty_count']}")
    if category == "AFFIDAVIT":
        lines.append(f"Sworn for {ctx['institution_name']}")
    if category == "FINANCIAL_RECORD":
        lines.append("Statement of income and expenditure enclosed")
    lines.append(f"Reference: {ctx['application_id']}")
    return lines


def write_digital_pdf(path: Path, lines: list[str], ctx: dict, pages: int = 1) -> None:
    pdf = canvas.Canvas(str(path), pagesize=A4)
    pdf.setTitle(TITLES[ctx["category"]])
    pdf.setAuthor(ctx["institution_name"])
    pdf.setSubject(f"VeriAI synthetic document {ctx['document_id']}")
    pdf.setCreator("VeriAI synthetic generator")
    width, height = A4
    per_page = 24
    chunks = [lines[index : index + per_page] for index in range(0, len(lines), per_page)]
    while len(chunks) < pages:
        chunks.append(["", "Continued.", f"Page {len(chunks) + 1}"])
    for page_index, chunk in enumerate(chunks, start=1):
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(56, height - 70, chunk[0])
        pdf.setFont("Helvetica", 10.5)
        y = height - 100
        for line in chunk[1:]:
            pdf.drawString(56, y, line)
            y -= 20
        pdf.setFont("Helvetica", 8)
        pdf.drawString(56, 40, f"{ctx['document_id']}  |  Page {page_index} of {len(chunks)}")
        pdf.showPage()
    pdf.save()


def _degrade(image: np.ndarray, quality: str, rng: random.Random) -> np.ndarray:
    # angle, blur kernel, noise sigma, contrast, jpeg quality, resolution factor
    if quality == "scan_clean":
        angle, blur, noise, contrast, jpeg, resample = 0.4, 0, 4, 0.95, 80, 1.0
    elif quality == "scan_poor":
        angle, blur, noise, contrast, jpeg, resample = 2.4, 5, 22, 0.68, 35, 0.72
    elif quality == "unreadable":
        angle, blur, noise, contrast, jpeg, resample = 9.0, 11, 55, 0.35, 15, 0.42
    else:  # tampered source
        angle, blur, noise, contrast, jpeg, resample = 0.5, 1, 6, 0.92, 88, 1.0

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    if resample < 1.0:
        height, width = gray.shape
        gray = cv2.resize(
            gray, (int(width * resample), int(height * resample)), interpolation=cv2.INTER_AREA
        )
        gray = cv2.resize(gray, (width, height), interpolation=cv2.INTER_LINEAR)
    gray = cv2.convertScaleAbs(gray, alpha=contrast, beta=-10)
    if blur:
        gray = cv2.GaussianBlur(gray, (blur, blur), 0)
    if noise:
        noise_field = np.random.default_rng(rng.randint(0, 10**6)).normal(0, noise, gray.shape)
        gray = np.clip(gray.astype(np.float32) + noise_field, 0, 255).astype(np.uint8)
    if angle:
        height, width = gray.shape
        matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
        gray = cv2.warpAffine(
            gray, matrix, (width, height), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )
    success, encoded = cv2.imencode(".jpg", gray, [int(cv2.IMWRITE_JPEG_QUALITY), jpeg])
    if not success:  # pragma: no cover
        raise RuntimeError("Failed to encode scan")
    return cv2.imdecode(encoded, cv2.IMREAD_COLOR)


def _splice(image: np.ndarray) -> np.ndarray:
    """Paste a re-compressed patch over the validity-date region to simulate an edit.

    The patch has a different compression history from its surroundings, which is
    the signal error-level analysis looks for.
    """
    height, width = image.shape[:2]
    top = int(height * 0.24)
    left = int(width * 0.10)
    patch = image[top : top + 44, left : left + 420].copy()
    success, encoded = cv2.imencode(".jpg", patch, [int(cv2.IMWRITE_JPEG_QUALITY), 30])
    if success:
        patch = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    image[top : top + 44, left : left + 420] = patch
    return image


def write_scanned_pdf(path: Path, source_pdf: Path, quality: str, rng: random.Random, tampered: bool = False) -> None:
    with pymupdf.open(source_pdf) as document:
        pixmap = document.load_page(0).get_pixmap(dpi=300, colorspace=pymupdf.csRGB, alpha=False)
        image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
            pixmap.height, pixmap.width, 3
        )
        image = cv2.cvtColor(image, cv2.COLOR_RGB2BGR)
    degraded = _degrade(image, quality, rng)
    if tampered:
        degraded = _splice(degraded)
        success, encoded = cv2.imencode(".jpg", degraded, [int(cv2.IMWRITE_JPEG_QUALITY), 55])
        degraded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    temp_image = path.with_suffix(".scan.jpg")
    success, buffer = cv2.imencode(".jpg", degraded, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not success:  # pragma: no cover
        raise RuntimeError("Failed to encode scan")
    buffer.tofile(str(temp_image))

    # Wrap the raster in an A4 PDF so the pipeline takes the scanned path (no text
    # layer) at realistic page dimensions rather than pixels-as-points.
    with pymupdf.open() as raster_pdf:
        page = raster_pdf.new_page(width=595, height=842)
        page.insert_image(page.rect, filename=str(temp_image))
        raster_pdf.save(str(path))
    temp_image.unlink(missing_ok=True)


def apply_metadata_anomaly(path: Path) -> None:
    with pymupdf.open(path) as document:
        metadata = document.metadata or {}
        document.set_metadata(
            {
                "title": metadata.get("title", ""),
                "author": metadata.get("author", ""),
                "subject": metadata.get("subject", ""),
                "creator": "Microsoft Word 2003",
                "producer": "Adobe Acrobat 8.0",
                "creationDate": "D:20260901120000Z",
                "modDate": "D:20010101000000Z",
            }
        )
        document.saveIncr()


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def generate(count: int, seed: int) -> dict:
    rng = random.Random(seed)
    if RAW_DIR.exists():
        shutil.rmtree(RAW_DIR)
    for directory in (RAW_DIR, DOC_ANNOTATIONS, APP_ANNOTATIONS):
        directory.mkdir(parents=True, exist_ok=True)

    documents: list[dict] = []
    applications: list[dict] = []
    app_index = 0
    # Only complete applications are generated: a truncated pack would create
    # phantom "missing document" findings that corrupt the evaluation.
    while len(documents) + len(CATEGORIES) <= count:
        app_index += 1
        application_id = f"APP-{app_index:04d}"
        scenario = SCENARIOS[(app_index - 1) % len(SCENARIOS)]
        institution_name, institution_code, address, state = INSTITUTIONS[(app_index - 1) % len(INSTITUTIONS)]
        # A mismatch must be an actually different institution, not a near-homoglyph
        # that a 90/100 fuzzy threshold should legitimately accept.
        mismatch_name = INSTITUTIONS[(app_index + 2) % len(INSTITUTIONS)][0]

        application_documents: list[dict] = []
        duplicate_source: dict | None = None

        for category in CATEGORIES:
            if len(documents) >= count:
                break
            if scenario == "missing_document" and category == "FIRE_SAFETY_CERT":
                continue

            document_index = len(documents) + 1
            document_id = f"DOC-{document_index:05d}"
            issue = date(2025, 4, 12)
            expiry = date(2027, 3, 31)
            faculty_count = 18
            name = institution_name
            quality = "digital"

            if category in ("FIRE_SAFETY_CERT",):
                quality = "scan_clean"
            if category == "FIRE_SAFETY_CERT" and app_index % 4 == 0:
                quality = "scan_poor"
            if category == "BUILDING_RECORD" and app_index % 3 == 0:
                quality = "scan_clean"

            if category == "FACULTY_RECORD" and scenario == "inconsistent_dates":
                issue = date(2027, 5, 1)
                expiry = date(2026, 5, 1)

            if category == "INFRASTRUCTURE_CERT" and scenario == "inconsistent_dates":
                issue = date(2026, 8, 1)
                expiry = date(2026, 2, 1)

            if scenario == "expired_certificate" and category == "FIRE_SAFETY_CERT":
                expiry = date(2026, 1, 15)

            if scenario == "institution_name_mismatch" and category in ("AFFIDAVIT", "BUILDING_RECORD"):
                name = mismatch_name

            if scenario == "inconsistent_dates" and category == "FACULTY_RECORD":
                faculty_count = 18

            if scenario == "unreadable_scan" and category == "INFRASTRUCTURE_CERT":
                quality = "unreadable"

            if scenario == "tampered_image" and category == "BUILDING_RECORD":
                quality = "scan_tampered"

            certificate_number = f"{PREFIX[category]}/{issue.year}/{document_index:04d}"
            context = {
                "category": category,
                "document_id": document_id,
                "application_id": application_id,
                "institution_name": name,
                "address": address,
                "certificate_number": certificate_number,
                "issue_date": issue,
                "expiry_date": expiry,
                "faculty_count": faculty_count,
            }
            lines = build_lines(category, context)
            path = RAW_DIR / f"{document_id}.pdf"

            if quality == "digital":
                pages = 2 if category == "FINANCIAL_RECORD" else 1
                write_digital_pdf(path, lines, context, pages=pages)
            else:
                staging = RAW_DIR / f"{document_id}.digital.pdf"
                write_digital_pdf(staging, lines, context, pages=1)
                write_scanned_pdf(
                    path,
                    staging,
                    quality,
                    rng,
                    tampered=(quality == "scan_tampered"),
                )
                staging.unlink(missing_ok=True)

            if scenario == "suspicious_pdf_metadata" and category == "FINANCIAL_RECORD":
                apply_metadata_anomaly(path)

            truth = {
                "document_id": document_id,
                "application_id": application_id,
                "category": category,
                "scenario": scenario,
                "quality_tier": quality,
                "file": str(path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "sha256": sha256_of(path),
                "fields": {
                    "institution_name": name,
                    "certificate_number": certificate_number,
                    "issue_date": iso(issue),
                    "expiry_date": iso(expiry),
                    **({"faculty_count": str(faculty_count)} if category in ("FACULTY_RECORD", "INFRASTRUCTURE_CERT") else {}),
                },
                "duplicate_of": None,
                "tampered": quality == "scan_tampered",
                "metadata_anomaly": scenario == "suspicious_pdf_metadata" and category == "FINANCIAL_RECORD",
                "missing_expected": scenario == "missing_document" and category == "FIRE_SAFETY_CERT",
                "text_lines": len(lines),
                "reference_text": "\n".join(lines),
            }

            if scenario == "duplicate_documents" and category == "FIRE_SAFETY_CERT":
                duplicate_source = truth

            documents.append(truth)
            application_documents.append(truth)
            with (DOC_ANNOTATIONS / f"{document_id}.json").open("w", encoding="utf-8") as handle:
                json.dump(truth, handle, indent=2)

        if duplicate_source is not None and len(documents) + 1 <= count:
            # Byte-identical re-upload under a second category.
            extra_index = len(documents) + 1
            extra_id = f"DOC-{extra_index:05d}"
            source_path = PROJECT_ROOT / duplicate_source["file"]
            target = RAW_DIR / f"{extra_id}.pdf"
            shutil.copyfile(source_path, target)
            extra = {
                **duplicate_source,
                "document_id": extra_id,
                "category": "BUILDING_RECORD",
                "file": str(target.relative_to(PROJECT_ROOT)).replace("\\", "/"),
                "sha256": duplicate_source["sha256"],
                "duplicate_of": duplicate_source["document_id"],
            }
            documents.append(extra)
            application_documents.append(extra)
            with (DOC_ANNOTATIONS / f"{extra_id}.json").open("w", encoding="utf-8") as handle:
                json.dump(extra, handle, indent=2)

        expected = list(EXPECTED_FINDINGS[scenario])
        if scenario == "missing_document":
            expected.append("compliance.fire_safety_required")
        application = {
            "application_id": application_id,
            "scenario": scenario,
            "institution_name": institution_name,
            "institution_code": institution_code,
            "address": address,
            "state": state,
            "application_type": "EXTENSION_OF_APPROVAL",
            "academic_year": "2026-27",
            "reference_date": iso(REFERENCE_DATE),
            "documents": [document["document_id"] for document in application_documents],
            "expected_findings": sorted(set(expected)),
        }
        applications.append(application)
        with (APP_ANNOTATIONS / f"{application_id}.json").open("w", encoding="utf-8") as handle:
            json.dump(application, handle, indent=2)

    # Top up to the requested document count with an explicit exact duplicate,
    # attributing the expected duplicate finding to the receiving application.
    top_up_index = 0
    while len(documents) < count:
        host = applications[top_up_index % len(applications)]
        source = next(
            (item for item in documents if item["application_id"] == host["application_id"]),
            None,
        )
        if source is None:  # pragma: no cover - every application has documents
            break
        extra_index = len(documents) + 1
        extra_id = f"DOC-{extra_index:05d}"
        target = RAW_DIR / f"{extra_id}.pdf"
        shutil.copyfile(PROJECT_ROOT / source["file"], target)
        extra = {
            **source,
            "document_id": extra_id,
            "file": str(target.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            "duplicate_of": source["document_id"],
        }
        documents.append(extra)
        host["documents"].append(extra_id)
        if "duplicate.exact" not in host["expected_findings"]:
            host["expected_findings"] = sorted(set(host["expected_findings"]) | {"duplicate.exact"})
        with (DOC_ANNOTATIONS / f"{extra_id}.json").open("w", encoding="utf-8") as handle:
            json.dump(extra, handle, indent=2)
        with (APP_ANNOTATIONS / f"{host['application_id']}.json").open("w", encoding="utf-8") as handle:
            json.dump(host, handle, indent=2)
        top_up_index += 1

    index = {
        "generated_with_seed": seed,
        "reference_date": iso(REFERENCE_DATE),
        "document_count": len(documents),
        "application_count": len(applications),
        "scenarios": SCENARIOS,
        "categories": CATEGORIES,
        "documents": documents,
        "applications": applications,
        "notice": (
            "Synthetic data generated for engineering evaluation only. Values are invented; "
            "no real institution, certificate or authority is represented."
        ),
    }
    with (ANNOTATIONS_DIR / "index.json").open("w", encoding="utf-8") as handle:
        json.dump(index, handle, indent=2)
    return index


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate the VeriAI synthetic corpus")
    parser.add_argument("--count", type=int, default=400)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    index = generate(args.count, args.seed)
    print(
        f"Generated {index['document_count']} documents across "
        f"{index['application_count']} applications with seed {index['generated_with_seed']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
