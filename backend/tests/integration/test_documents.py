from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_headers, login, make_pdf, register_institution


def _upload(client: TestClient, headers: dict, application_id: int, data: bytes | None = None, name: str = "fire.pdf"):
    return client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(application_id), "category": "FIRE_SAFETY_CERT"},
        files={"file": (name, data if data is not None else make_pdf(), "application/pdf")},
        headers=headers,
    )


def test_upload_list_download_render_delete(client: TestClient, institution: dict, application: dict):
    response = _upload(client, institution["headers"], application["id"])
    assert response.status_code == 201, response.text
    document = response.json()["document"]
    assert document["sha256"]
    assert document["size_bytes"] > 100
    # Uploads are processed inline in the test configuration.
    assert document["status"] == "PROCESSED"
    assert response.json()["idempotent_replay"] is False

    listing = client.get(
        f"/api/v1/documents?application_id={application['id']}", headers=institution["headers"]
    )
    assert listing.status_code == 200
    assert listing.json()["total"] == 1

    detail = client.get(f"/api/v1/documents/{document['id']}", headers=institution["headers"])
    assert detail.status_code == 200
    assert detail.json()["job"]["status"] == "DONE"

    download = client.get(f"/api/v1/documents/{document['id']}/file", headers=institution["headers"])
    assert download.status_code == 200
    assert download.headers["content-type"] == "application/pdf"
    assert download.content.startswith(b"%PDF")

    page = client.get(
        f"/api/v1/documents/{document['id']}/pages/1.png", headers=institution["headers"]
    )
    assert page.status_code == 200
    assert page.content.startswith(b"\x89PNG")

    out_of_range = client.get(
        f"/api/v1/documents/{document['id']}/pages/99.png", headers=institution["headers"]
    )
    assert out_of_range.status_code == 422

    deleted = client.delete(f"/api/v1/documents/{document['id']}", headers=institution["headers"])
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/documents/{document['id']}", headers=institution["headers"]).status_code == 404


def test_identical_upload_is_an_idempotent_replay(client: TestClient, institution: dict, application: dict):
    payload = make_pdf("Duplicate content")
    first = _upload(client, institution["headers"], application["id"], payload)
    second = _upload(client, institution["headers"], application["id"], payload)
    assert first.status_code == second.status_code == 201
    assert second.json()["idempotent_replay"] is True
    assert second.json()["document"]["id"] == first.json()["document"]["id"]
    listing = client.get(
        f"/api/v1/documents?application_id={application['id']}", headers=institution["headers"]
    ).json()
    assert listing["total"] == 1


def test_unsupported_and_empty_files_are_rejected(client: TestClient, institution: dict, application: dict):
    text_file = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(application["id"]), "category": "OTHER"},
        files={"file": ("notes.txt", b"plain text", "text/plain")},
        headers=institution["headers"],
    )
    assert text_file.status_code == 415
    assert text_file.json()["error"]["code"] == "unsupported_file_type"

    empty = _upload(client, institution["headers"], application["id"], b"")
    assert empty.status_code == 415


def test_upload_is_scoped_to_application_owner(
    client: TestClient, institution: dict, officer: dict, application: dict
):
    register_institution(client, email="other@beta.edu", name="Beta College", code="BETA-001")
    beta_headers = auth_headers(login(client, "other@beta.edu"))
    denied = _upload(client, beta_headers, application["id"])
    assert denied.status_code == 403

    officer_upload = _upload(client, officer["headers"], application["id"])
    assert officer_upload.status_code == 403  # officers review; they do not submit documents


def test_document_endpoints_require_auth(client: TestClient, application: dict):
    assert client.get(f"/api/v1/documents?application_id={application['id']}").status_code == 401
    assert client.get("/api/v1/documents/1/file").status_code == 401


def test_upload_to_approved_application_is_locked(
    client: TestClient, institution: dict, officer: dict, application: dict
):
    _upload(client, institution["headers"], application["id"])
    client.post(f"/api/v1/applications/{application['id']}/submit", headers=institution["headers"])
    client.post(
        f"/api/v1/applications/{application['id']}/review",
        json={"decision": "REJECT", "comments": "Incomplete evidence pack"},
        headers=officer["headers"],
    )
    locked = _upload(client, institution["headers"], application["id"], make_pdf("Another doc"))
    assert locked.status_code == 403
    assert locked.json()["error"]["code"] == "application_locked"
