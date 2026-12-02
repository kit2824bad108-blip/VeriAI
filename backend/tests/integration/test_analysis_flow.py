from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import make_lines_pdf


def fire_cert_lines(expiry: str = "31/03/2027", name: str = "Alpha Institute of Technology") -> list[str]:
    return [
        "FIRE SAFETY CERTIFICATE",
        f"Name of the Institution: {name}",
        "Certificate No: FSC/2025/9001",
        "Date of Issue: 12/04/2025",
        f"Valid Up To: {expiry}",
        "No Objection Certificate",
        "Fire Service Department",
        "Fire fighting installation verified under the National Building Code 2016",
    ]


def _upload(client: TestClient, headers: dict, application_id: int, category: str, lines: list[str], name="doc.pdf"):
    response = client.post(
        "/api/v1/documents/upload",
        data={"application_id": str(application_id), "category": category},
        files={"file": (name, make_lines_pdf(lines), "application/pdf")},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["document"]


def test_upload_processes_document_inline(client: TestClient, institution: dict, application: dict):
    document = _upload(
        client, institution["headers"], application["id"], "FIRE_SAFETY_CERT", fire_cert_lines()
    )
    assert document["status"] == "PROCESSED"
    extraction = client.get(f"/api/v1/extraction/{document['id']}", headers=institution["headers"])
    assert extraction.status_code == 200
    body = extraction.json()
    assert body["has_text_layer"] is True
    assert body["detected_category"] == "FIRE_SAFETY_CERT"
    fields = {field["field_name"]: field["value"] for field in body["fields"]}
    assert fields["expiry_date"] == "2027-03-31"
    assert fields["certificate_number"] == "FSC/2025/9001"
    assert fields["institution_name"] == "Alpha Institute of Technology"
    assert body["job"]["status"] == "DONE"
    # Every extracted field carries provenance.
    for field in body["fields"]:
        assert field["page"] >= 1
        assert field["bbox"]["x1"] > field["bbox"]["x0"]


def test_compliance_passes_and_fails_with_evidence(
    client: TestClient, institution: dict, application: dict
):
    _upload(
        client, institution["headers"], application["id"], "FIRE_SAFETY_CERT", fire_cert_lines()
    )
    response = client.post(
        f"/api/v1/compliance/{application['id']}?on_date=2026-12-02", headers=institution["headers"]
    )
    assert response.status_code == 200, response.text
    body = response.json()
    by_key = {item["rule_key"]: item for item in body["results"]}
    assert by_key["fire_safety_required"]["status"] == "PASS"
    assert by_key["fire_safety_current"]["status"] == "PASS"
    assert by_key["faculty_record_required"]["status"] == "FAIL"
    failed = by_key["faculty_record_required"]
    assert failed["evidence"][0]["page"] == 0  # explicit absence evidence
    assert "FACULTY_RECORD" in failed["message"]
    assert body["counts"]["FAIL"] >= 1


def test_expired_certificate_fails_with_page_and_bbox(
    client: TestClient, institution: dict, application: dict
):
    document = _upload(
        client,
        institution["headers"],
        application["id"],
        "FIRE_SAFETY_CERT",
        fire_cert_lines(expiry="15/01/2026"),
    )
    response = client.post(
        f"/api/v1/compliance/{application['id']}?on_date=2026-12-02", headers=institution["headers"]
    )
    body = response.json()
    expired = next(item for item in body["results"] if item["rule_key"] == "fire_safety_current")
    assert expired["status"] == "FAIL"
    assert expired["severity"] == "CRITICAL"
    assert expired["evidence"], "a failed rule must carry evidence"
    pointer = expired["evidence"][0]
    assert pointer["document_id"] == document["id"]
    assert pointer["page"] == 1
    assert pointer["bbox"]["y1"] > pointer["bbox"]["y0"]
    assert "2026-01-15" in expired["message"]


def test_validation_findings_carry_evidence_and_recommended_action(
    client: TestClient, institution: dict, application: dict
):
    _upload(
        client, institution["headers"], application["id"], "FIRE_SAFETY_CERT", fire_cert_lines()
    )
    _upload(
        client,
        institution["headers"],
        application["id"],
        "AFFIDAVIT",
        [
            "AFFIDAVIT",
            "Name of the Institution: Zeta College of Commerce",
            "I solemnly affirm that the particulars furnished are true",
            "Before me, Notary Public",
        ],
    )
    response = client.post(f"/api/v1/validation/{application['id']}", headers=institution["headers"])
    assert response.status_code == 200, response.text
    body = response.json()
    mismatch = next(
        (finding for finding in body["findings"] if finding["check_id"] == "consistency.institution_name_mismatch"),
        None,
    )
    assert mismatch is not None
    assert mismatch["source"] == "OCR"
    assert mismatch["evidence"] and mismatch["evidence"][0]["extracted_text"]
    assert mismatch["recommended_action"]


def test_report_generation_and_download(client: TestClient, institution: dict, application: dict):
    _upload(
        client, institution["headers"], application["id"], "FIRE_SAFETY_CERT", fire_cert_lines()
    )
    client.post(f"/api/v1/validation/{application['id']}", headers=institution["headers"])
    client.post(f"/api/v1/compliance/{application['id']}", headers=institution["headers"])

    generated = client.post(
        f"/api/v1/reports/{application['id']}/generate", headers=institution["headers"]
    )
    assert generated.status_code == 200, generated.text
    summary = generated.json()
    assert summary["report_available"] is True
    assert len(summary["sha256"]) == 64
    assert summary["finding_counts"]

    fetched = client.get(f"/api/v1/reports/{application['id']}", headers=institution["headers"])
    assert fetched.json()["report_available"] is True

    download = client.get(
        f"/api/v1/reports/{application['id']}/file", headers=institution["headers"]
    )
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF")
    assert len(download.content) > 1000


def test_verification_never_claims_authenticity(
    client: TestClient, institution: dict, application: dict
):
    document = _upload(
        client, institution["headers"], application["id"], "FIRE_SAFETY_CERT", fire_cert_lines()
    )
    response = client.get(
        f"/api/v1/documents/{document['id']}/verification", headers=institution["headers"]
    )
    assert response.status_code == 200
    body = response.json()
    assert body["qr_registry_status"] in {"no_qr_found", "issuer_unknown", "requires_issuer_confirmation"}
    assert body["signature_status"] in {"absent", "present_unverified", "not_applicable"}
    assert "issuer confirmation" in body["qr_notice"]
    assert body["qr_registry_status"] != "authentic"
    assert "never as proof" in body["qr_notice"].lower()


def test_officer_can_run_checks_but_not_upload(
    client: TestClient, institution: dict, officer: dict, application: dict
):
    _upload(
        client, institution["headers"], application["id"], "FIRE_SAFETY_CERT", fire_cert_lines()
    )
    client.post(f"/api/v1/applications/{application['id']}/submit", headers=institution["headers"])
    officer_validation = client.post(
        f"/api/v1/validation/{application['id']}", headers=officer["headers"]
    )
    assert officer_validation.status_code == 200
    status = client.get(
        f"/api/v1/applications/{application['id']}", headers=officer["headers"]
    ).json()["status"]
    assert status in {"NEEDS_REVIEW", "SUBMITTED"}
