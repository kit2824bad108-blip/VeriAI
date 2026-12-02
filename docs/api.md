# API

Base path `/api/v1`. JSON in and out, except multipart uploads and file downloads. All routes except
`/auth/register`, `/auth/login`, `/auth/refresh` and `/health` require
`Authorization: Bearer <access token>`.

## Envelopes

Errors use one shape:

```json
{ "error": { "code": "application_locked", "message": "Application in status APPROVED is read-only", "details": {} } }
```

Paginated collections:

```json
{ "items": [], "total": 0, "page": 1, "page_size": 20 }
```

`page_size` is capped at 100 (documents at 100, audit at 200).

## Authentication

| Method | Path | Body | Notes |
| --- | --- | --- | --- |
| POST | `/auth/register` | email, password, full_name, institution_name, optional code/city/state | Creates INSTITUTION only; officers/admins are provisioned |
| POST | `/auth/login` | email, password | Returns access + refresh tokens |
| POST | `/auth/refresh` | refresh_token | Token rotation; refresh tokens cannot call other routes |
| GET | `/users/me` | — | Current profile with institution |

## Applications

| Method | Path | Capability |
| --- | --- | --- |
| POST | `/applications` | applications:create |
| GET | `/applications?page&page_size&status&application_type&q` | applications:read |
| GET | `/applications/{id}` | applications:read (ownership enforced) |
| PUT | `/applications/{id}` | applications:update |
| DELETE | `/applications/{id}` | applications:delete (draft/submitted for institutions) |
| POST | `/applications/{id}/submit` | applications:submit (requires ≥1 document) |
| POST | `/applications/{id}/review` | reviews:write (OFFICER/ADMIN); records the human decision |

## Documents and extraction

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/documents/upload` | multipart `application_id`, `category`, `file`; PDF/PNG/JPEG ≤ 25 MB; identical bytes replay the existing document |
| GET | `/documents?application_id=` | paginated metadata |
| GET | `/documents/{id}` | metadata + extracted fields + latest job |
| GET | `/documents/{id}/file` | authenticated original download |
| GET | `/documents/{id}/pages/{page}.png` | page render for the evidence viewer |
| GET | `/documents/{id}/verification` | QR payloads + signature presence, with "requires issuer confirmation" wording |
| POST | `/extraction/{id}` | queue another processing pass (202 with job) |
| GET | `/extraction/{id}` | status, detected category, OCR confidence, fields with page + bbox |
| DELETE | `/documents/{id}` | removes metadata and stored files (draft/submitted/needs-review only) |

## Checks

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/validation/{application_id}` | runs consistency, duplicate, metadata, tamper, readability and anomaly checks; replaces prior OCR/MODEL findings |
| GET | `/validation/{application_id}` | findings with evidence and `recommended_action` |
| POST | `/compliance/{application_id}?on_date=` | evaluates applicable rule versions; replaces prior RULE findings and compliance results |
| GET | `/compliance/{application_id}` | per-rule status, message, evidence, rule version |

Both POST routes return 409 while documents are still processing.

## Reports and audit

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/reports/{application_id}/generate` | builds the ReportLab PDF; returns counts + sha256 |
| GET | `/reports/{application_id}` | availability, generation time, counts, decision |
| GET | `/reports/{application_id}/file` | streams the latest PDF |
| GET | `/audit/{application_id}` | paginated audit entries with actor name/role |
| GET | `/jobs/{document_id}` | latest processing job |

## Capabilities (RBAC)

| Capability | INSTITUTION | OFFICER | ADMIN |
| --- | --- | --- | --- |
| applications:create/read | ✓ (own) | ✓ | ✓ |
| applications:update/delete | ✓ (own) | — | ✓ |
| applications:submit | ✓ | — | — |
| documents:upload/delete | ✓ (own) | — | ✓ |
| documents:read | ✓ (own) | ✓ | ✓ |
| extraction/validation/compliance:run | ✓ (own) | ✓ | ✓ |
| reports:read/generate | ✓ (own) | ✓ | ✓ |
| reviews:write | — | ✓ | ✓ |
| audit:read | ✓ (own) | ✓ | ✓ |
| rules:write | — | — | ✓ |

Institutions can only reach their own applications; cross-institution access returns 403 rather than
404 so existence is not disclosed through the error body.

## Example

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"registrar@alpha.edu","password":"DemoPass1"}'

curl -s -X POST http://127.0.0.1:8000/api/v1/documents/upload \
  -H "Authorization: Bearer $TOKEN" \
  -F application_id=1 -F category=FIRE_SAFETY_CERT -F file=@datasets/raw/DOC-00002.pdf
```
