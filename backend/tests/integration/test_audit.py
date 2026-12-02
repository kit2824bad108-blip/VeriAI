from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import make_pdf


def test_state_changing_requests_are_audited(client: TestClient, institution: dict, application: dict):
    client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(application["id"]), "category": "FIRE_SAFETY_CERT"},
        files={"file": ("fire.pdf", make_pdf(), "application/pdf")},
        headers=institution["headers"],
    )
    response = client.get(f"/api/v1/audit/{application['id']}", headers=institution["headers"])
    assert response.status_code == 200
    body = response.json()
    actions = [item["action"] for item in body["items"]]
    # The application was created and a document uploaded (both POSTs).
    assert any(action.startswith("applications.") for action in actions)
    assert any(action.startswith("documents.") for action in actions)
    upload_entry = next(item for item in body["items"] if item["action"].startswith("documents."))
    assert upload_entry["actor_name"] == "Registrar Alpha"
    assert upload_entry["actor_role"] == "INSTITUTION"
    assert upload_entry["status_code"] == 201


def test_institution_cannot_read_another_institutions_audit(
    client: TestClient, institution: dict, application: dict
):
    from tests.conftest import auth_headers, login, register_institution

    register_institution(client, email="other@beta.edu", name="Beta College", code="BETA-001")
    beta = auth_headers(login(client, "other@beta.edu"))
    assert client.get(f"/api/v1/audit/{application['id']}", headers=beta).status_code == 403
