from __future__ import annotations

import os
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="veriai-tests-"))
# TEST_DATABASE_URL lets CI or a developer run the same suite against PostgreSQL.
_TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", f"sqlite+pysqlite:///{(_TMP / 'test.db').as_posix()}"
)
os.environ.update(
    {
        "ENVIRONMENT": "test",
        "SECRET_KEY": "test-secret-key-not-for-production",
        "DATABASE_URL": _TEST_DATABASE_URL,
        "STORAGE_ROOT": str(_TMP / "storage"),
        # Tests process uploads inline so validation/compliance can be exercised.
        "PIPELINE_SYNC": "true",
        "PIPELINE_WORKERS": "0",
        "AUTO_CREATE_TABLES": "true",
        "RATE_LIMIT_PER_MINUTE": "100000",
        "ACCESS_TOKEN_MINUTES": "30",
    }
)

import pymupdf  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, User, UserRole  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture()
def client() -> Iterator[TestClient]:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    from app.config import settings

    settings.ensure_dirs()
    with TestClient(app) as test_client:
        yield test_client


def registration_payload(
    *,
    email: str = "registrar@alpha.edu",
    name: str = "Alpha Institute of Technology",
    code: str = "ALPHA-001",
    password: str = "CorrectHorse1",
) -> dict:
    return {
        "email": email,
        "password": password,
        "full_name": "Registrar Alpha",
        "institution_name": name,
        "institution_code": code,
        "city": "Pune",
        "state": "Maharashtra",
    }


def register_institution(
    client: TestClient,
    *,
    email: str = "registrar@alpha.edu",
    name: str = "Alpha Institute of Technology",
    code: str = "ALPHA-001",
) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "CorrectHorse1",
            "full_name": "Registrar Alpha",
            "institution_name": name,
            "institution_code": code,
            "city": "Pune",
            "state": "Maharashtra",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(client: TestClient, email: str, password: str = "CorrectHorse1") -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def institution(client: TestClient) -> dict:
    user = register_institution(client)
    token = login(client, user["email"])
    return {"user": user, "headers": auth_headers(token), "token": token}


@pytest.fixture()
def officer(client: TestClient) -> dict:
    """Officers are provisioned, never self-registered."""
    with SessionLocal() as db:
        officer = User(
            email="officer@veriai.gov",
            password_hash=hash_password("OfficerPass1"),
            full_name="Reviewing Officer",
            role=UserRole.OFFICER,
        )
        db.add(officer)
        db.commit()
    token = login(client, "officer@veriai.gov", "OfficerPass1")
    return {"headers": auth_headers(token), "token": token}


@pytest.fixture()
def admin(client: TestClient) -> dict:
    with SessionLocal() as db:
        admin = User(
            email="admin@veriai.gov",
            password_hash=hash_password("AdminPass1"),
            full_name="Platform Admin",
            role=UserRole.ADMIN,
        )
        db.add(admin)
        db.commit()
    token = login(client, "admin@veriai.gov", "AdminPass1")
    return {"headers": auth_headers(token), "token": token}


def make_pdf(text: str = "Fire Safety Certificate\nCertificate No: FSC/2024/1234") -> bytes:
    return make_lines_pdf(text.splitlines())


def make_lines_pdf(lines: list[str]) -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_textbox(
        pymupdf.Rect(56, 56, 540, 780), "\n".join(lines), fontsize=10, lineheight=1.5
    )
    data = document.tobytes()
    document.close()
    return data


@pytest.fixture()
def application(client: TestClient, institution: dict) -> dict:
    response = client.post(
        "/api/v1/applications",
        json={"application_type": "EXTENSION_OF_APPROVAL", "academic_year": "2026-27"},
        headers=institution["headers"],
    )
    assert response.status_code == 201, response.text
    return response.json()
