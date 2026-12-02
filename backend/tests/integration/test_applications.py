from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, login, register_institution


def _create(client: TestClient, headers: dict, **overrides) -> dict:
    payload = {"application_type": "EXTENSION_OF_APPROVAL", "academic_year": "2026-27"}
    payload.update(overrides)
    response = client.post("/api/v1/applications", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_create_list_get_update_delete(client: TestClient, institution: dict):
    created = _create(client, institution["headers"])
    assert created["status"] == "DRAFT"
    assert created["institution_name"] == "Alpha Institute of Technology"
    assert created["document_count"] == 0

    listing = client.get("/api/v1/applications", headers=institution["headers"])
    assert listing.status_code == 200
    page = listing.json()
    assert page["total"] == 1
    assert page["page"] == 1 and page["page_size"] == 20
    assert page["items"][0]["id"] == created["id"]

    detail = client.get(f"/api/v1/applications/{created['id']}", headers=institution["headers"])
    assert detail.status_code == 200
    assert detail.json()["documents"] == []

    updated = client.put(
        f"/api/v1/applications/{created['id']}",
        json={"notes": "Submitted for extension", "academic_year": "2027-28"},
        headers=institution["headers"],
    )
    assert updated.status_code == 200
    assert updated.json()["notes"] == "Submitted for extension"

    deleted = client.delete(f"/api/v1/applications/{created['id']}", headers=institution["headers"])
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/applications/{created['id']}", headers=institution["headers"]).status_code == 404


def test_submit_requires_documents(client: TestClient, institution: dict, application: dict):
    response = client.post(
        f"/api/v1/applications/{application['id']}/submit", headers=institution["headers"]
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_documents"


def test_officer_sees_all_institutions_but_institutions_do_not(
    client: TestClient, institution: dict, officer: dict
):
    alpha = _create(client, institution["headers"])

    register_institution(client, email="other@beta.edu", name="Beta College", code="BETA-001")
    beta_headers = auth_headers(login(client, "other@beta.edu"))

    assert client.get(f"/api/v1/applications/{alpha['id']}", headers=beta_headers).status_code == 403
    assert client.get("/api/v1/applications", headers=beta_headers).json()["total"] == 0
    assert client.get(f"/api/v1/applications/{alpha['id']}", headers=officer["headers"]).status_code == 200
    assert client.get("/api/v1/applications", headers=officer["headers"]).json()["total"] == 1


def test_officer_must_specify_institution(client: TestClient, officer: dict):
    response = client.post(
        "/api/v1/applications",
        json={"application_type": "EXTENSION_OF_APPROVAL", "academic_year": "2026-27"},
        headers=officer["headers"],
    )
    assert response.status_code == 422


def test_invalid_application_type_is_rejected(client: TestClient, institution: dict):
    response = client.post(
        "/api/v1/applications",
        json={"application_type": "MAGIC", "academic_year": "2026-27"},
        headers=institution["headers"],
    )
    assert response.status_code == 422
    assert response.json()["error"]["details"]["field"] == "application_type"


def test_institution_cannot_delete_after_approval(client: TestClient, institution: dict, officer: dict):
    created = _create(client, institution["headers"])
    # Upload nothing: submission requires a document, so drive the officer path via review on SUBMITTED.
    from tests.conftest import make_pdf

    client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(created["id"]), "category": "FIRE_SAFETY_CERT"},
        files={"file": ("fire.pdf", make_pdf(), "application/pdf")},
        headers=institution["headers"],
    )
    client.post(f"/api/v1/applications/{created['id']}/submit", headers=institution["headers"])
    reviewed = client.post(
        f"/api/v1/applications/{created['id']}/review",
        json={"decision": "APPROVE", "comments": "Documents verified manually"},
        headers=officer["headers"],
    )
    assert reviewed.status_code == 201
    denied = client.delete(f"/api/v1/applications/{created['id']}", headers=institution["headers"])
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "application_locked"


def test_institution_cannot_record_review(client: TestClient, institution: dict, application: dict):
    response = client.post(
        f"/api/v1/applications/{application['id']}/review",
        json={"decision": "APPROVE", "comments": "self approval"},
        headers=institution["headers"],
    )
    assert response.status_code == 403


def test_pagination_bounds(client: TestClient, institution: dict):
    for year in ("2026-27", "2027-28", "2028-29"):
        _create(client, institution["headers"], academic_year=year)
    page = client.get(
        "/api/v1/applications?page=2&page_size=2", headers=institution["headers"]
    ).json()
    assert page["total"] == 3
    assert len(page["items"]) == 1
    assert client.get("/api/v1/applications?page_size=500", headers=institution["headers"]).status_code == 422
