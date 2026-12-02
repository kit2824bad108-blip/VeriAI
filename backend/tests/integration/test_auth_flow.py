from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import registration_payload


def test_register_login_me_and_refresh(client: TestClient):
    created = client.post("/api/v1/auth/register", json=registration_payload())
    assert created.status_code == 201
    body = created.json()
    assert body["role"] == "INSTITUTION"
    assert body["institution"]["name"] == "Alpha Institute of Technology"
    assert "password_hash" not in body

    tokens = client.post(
        "/api/v1/auth/login",
        json={"email": "registrar@alpha.edu", "password": "CorrectHorse1"},
    )
    assert tokens.status_code == 200
    pair = tokens.json()
    assert pair["token_type"] == "bearer"

    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {pair['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == "registrar@alpha.edu"

    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]})
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]

    # A refresh token must not authenticate API calls.
    wrong = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {pair['refresh_token']}"})
    assert wrong.status_code == 401
    assert wrong.json()["error"]["code"] == "wrong_token_type"


def test_duplicate_email_uses_error_envelope(client: TestClient):
    assert client.post("/api/v1/auth/register", json=registration_payload()).status_code == 201
    duplicate = client.post("/api/v1/auth/register", json=registration_payload())
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "email_taken"


def test_bad_credentials_do_not_reveal_account_existence(client: TestClient):
    client.post("/api/v1/auth/register", json=registration_payload())
    wrong = client.post(
        "/api/v1/auth/login", json={"email": "registrar@alpha.edu", "password": "nope-nope"}
    )
    unknown = client.post(
        "/api/v1/auth/login", json={"email": "ghost@alpha.edu", "password": "nope-nope"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_missing_token_and_schema_errors(client: TestClient):
    assert client.get("/api/v1/users/me").status_code == 401
    invalid = client.post(
        "/api/v1/auth/register",
        json={"email": "not-an-email", "password": "short", "full_name": "X"},
    )
    assert invalid.status_code == 422
    payload = invalid.json()["error"]
    assert payload["code"] == "validation_error"
    assert payload["details"]["fields"]


def test_health_is_public(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
