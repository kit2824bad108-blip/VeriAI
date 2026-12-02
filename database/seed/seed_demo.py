#!/usr/bin/env python
"""Seed a demo workspace: institutions, users, applications and synthetic documents.

Documents come from the generated corpus in datasets/raw, so run the corpus
generator first if it is missing. Processing runs inline here (no worker needed).

Usage:
    PYTHONPATH=backend python database/seed/seed_demo.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app.config import settings  # noqa: E402
from app.core.analysis import run_compliance_for_application, run_validation_for_application  # noqa: E402
from app.core.pipeline_runner import process_document_job  # noqa: E402
from app.core.rules_seed import sync_rules  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.core.storage import upload_path  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.models import (  # noqa: E402
    Application,
    Base,
    Document,
    DocumentCategory,
    DocumentProcessingJob,
    Institution,
    JobStatus,
    User,
    UserRole,
)
from reporting.pdf_generator import render_report  # noqa: E402
from reporting.report_builder import build_report_data  # noqa: E402
from sqlalchemy import select  # noqa: E402

ANNOTATIONS = PROJECT_ROOT / "datasets" / "annotations" / "index.json"
DEMO_PASSWORD = "DemoPass1"
DEMO_EMAILS = {
    "registrar@alpha.edu": "Alpha Institute of Technology",
    "registrar@beta.edu": "Beta College of Engineering",
    "registrar@gamma.edu": "Gamma Institute of Science",
}


def _copy_document(application: Application, truth: dict) -> Document:
    source = PROJECT_ROOT / truth["file"]
    document = Document(
        application_id=application.id,
        category=DocumentCategory(truth["category"]),
        original_filename=source.name,
        stored_path="",
        mime_type="application/pdf",
        size_bytes=0,
        sha256="",
        detected_category=None,
    )
    return document


def seed() -> int:
    if not ANNOTATIONS.exists():
        print("Corpus missing. Run: python datasets/synthetic/generate.py --count 400 --seed 42")
        return 1
    index = json.loads(ANNOTATIONS.read_text(encoding="utf-8"))
    truths = {document["document_id"]: document for document in index["documents"]}
    settings.ensure_dirs()
    Base.metadata.create_all(engine)

    with SessionLocal() as db:
        sync_rules(db)
        if db.scalar(select(User).where(User.email == "officer@veriai.gov")):
            print("Demo data already present; nothing to do.")
            return 0

        institutions: dict[str, Institution] = {}
        for email, institution_name in DEMO_EMAILS.items():
            institution = db.scalar(select(Institution).where(Institution.name == institution_name))
            if institution is None:
                institution = Institution(
                    name=institution_name,
                    code=f"{institution_name.split()[0].upper()}-DEMO",
                    city="Pune" if "Alpha" in institution_name else "Nashik",
                    state="Maharashtra",
                )
                db.add(institution)
                db.flush()
            institutions[institution_name] = institution
            db.add(
                User(
                    email=email,
                    password_hash=hash_password(DEMO_PASSWORD),
                    full_name=f"Registrar, {institution_name}",
                    role=UserRole.INSTITUTION,
                    institution_id=institution.id,
                )
            )

        officer = User(
            email="officer@veriai.gov",
            password_hash=hash_password(DEMO_PASSWORD),
            full_name="Reviewing Officer",
            role=UserRole.OFFICER,
        )
        admin = User(
            email="admin@veriai.gov",
            password_hash=hash_password(DEMO_PASSWORD),
            full_name="Platform Admin",
            role=UserRole.ADMIN,
        )
        db.add_all([officer, admin])
        db.commit()

        seeded_applications: list[Application] = []
        for annotation in index["applications"][:3]:
            institution = institutions.get(annotation["institution_name"])
            if institution is None:
                continue
            application = Application(
                institution_id=institution.id,
                application_type=annotation["application_type"],
                academic_year=annotation["academic_year"],
                status="SUBMITTED",
                submitted_at=datetime.now(UTC),
                notes=f"Demo pack; scenario: {annotation['scenario']}",
            )
            db.add(application)
            db.flush()
            seeded_applications.append(application)

            for document_id in annotation["documents"]:
                truth = truths[document_id]
                source = PROJECT_ROOT / truth["file"]
                document = _copy_document(application, truth)
                db.add(document)
                db.flush()
                target = upload_path(application.id, document.id, ".pdf")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                document.stored_path = str(target)
                document.size_bytes = target.stat().st_size
                document.sha256 = hashlib.sha256(target.read_bytes()).hexdigest()
                job = DocumentProcessingJob(document_id=document.id, status=JobStatus.RUNNING)
                db.add(job)
                db.flush()
                db.commit()
                process_document_job(job.id)
            db.commit()

            run_validation_for_application(db, application)
            run_compliance_for_application(db, application, on_date=datetime.now(UTC).date())
            db.refresh(application)

        first = seeded_applications[0]
        data = build_report_data(db, first, generated_by="Demo seed")
        render_report(data, settings.reports_dir / str(first.id) / "latest.pdf")

    print("Demo workspace ready.")
    print("  institution: registrar@alpha.edu / DemoPass1")
    print("  institution: registrar@beta.edu  / DemoPass1")
    print("  institution: registrar@gamma.edu / DemoPass1")
    print("  officer:     officer@veriai.gov  / DemoPass1")
    print("  admin:       admin@veriai.gov    / DemoPass1")
    return 0


if __name__ == "__main__":
    sys.exit(seed())
