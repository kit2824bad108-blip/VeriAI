# Architecture

VeriAI is a modular monolith: one FastAPI application, one PostgreSQL database (SQLite for local
development and tests), one React client. There are no microservices, no message broker and no
external AI service.

## Request path

```
React (Vite dev server or Nginx)
  → /api/v1 (JWT bearer)
    → FastAPI routers (app/api/v1)
      → dependencies: authentication, RBAC capability, resource ownership
        → services (app/core): storage, rules sync, analysis persistence, jobs
          → pure packages: document_ai, validation, compliance, explainability, reporting
            → SQLAlchemy models (app/models)
```

The arrow between `app/core` and the pure packages is one-way. `app/core/pipeline_runner.py` and
`app/core/analysis.py` are the only adapters that know about both a database session and a pipeline
result. `backend/tests/unit/test_architecture.py` fails the suite if `document_ai`, `validation`,
`compliance`, `explainability` or `ml` import anything from `app`. `reporting` is the deliberate
exception: it renders persisted rows into a PDF.

## Packages

| Path | Responsibility |
| --- | --- |
| `backend/app/api/v1` | HTTP surface only: parse, authorise, delegate, serialise |
| `backend/app/core` | security, RBAC, audit middleware, storage, job queue, analysis persistence, rule sync |
| `backend/app/models` | SQLAlchemy 2.0 models, one file per aggregate |
| `backend/document_ai` | text layer, preprocessing, OCR, classification, field extraction, pipeline |
| `backend/validation` | evidence types and guard, consistency, duplicates, anomalies, orchestration |
| `backend/compliance` | rule loader, engine, JSON rules, outcome→finding mapping |
| `backend/explainability` | QR decoding, issuer registry lookup, signature presence reporting |
| `backend/reporting` | report data assembly and ReportLab PDF |
| `backend/ml` | synthetic-data evaluation, metrics, trained model artifacts |

## Invariants

1. **No evidence, no finding.** `validation/evidence/guard.py` raises if a finding has no evidence
   pointer, an invalid page, or empty extracted text. Missing-document findings use an explicit
   absence pointer (page 0, document_id null) rather than being evidence-free.
2. **Original files are immutable.** Uploads are written once to
   `storage/uploads/<application>/<document>/original.<ext>`; derived artifacts go to
   `storage/processed/`, reports to `storage/reports/`. Nothing under `storage/` is web-served;
   downloads go through authenticated endpoints with path traversal guards.
3. **AI output never changes regulatory status by itself.** Only `POST
   /applications/{id}/review` (OFFICER/ADMIN) sets APPROVED/REJECTED. Automated checks may move a
   SUBMITTED application to NEEDS_REVIEW.
4. **Predictions are labelled.** Every finding and evidence row records `source` = RULE, MODEL or
   OCR, and the UI renders the three differently.
5. **Rules are data.** Rule JSON files carry semver, effective dates and, for thresholds, a
   `threshold_basis`. The database stores immutable rule versions so findings can cite the version
   used.

## Data model

`users`, `institutions`, `applications`, `documents`, `extracted_fields`,
`document_processing_jobs`, `validation_findings`, `evidence_records`, `compliance_rules`,
`compliance_rule_versions`, `compliance_results`, `review_decisions`, `audit_logs`
(plus `rule_evaluation_counts` used for counts).

Key relationships: institution 1–N applications; application 1–N documents; document 1–N
extracted fields; application 1–N findings; finding 1–N evidence records; rule 1–N versions;
officers write review decisions.

## Background processing

The fixed stack has no broker, so jobs live in `document_processing_jobs` and a small thread pool
claims them with an atomic `UPDATE … WHERE status='QUEUED'`. On startup, rows left `RUNNING` by a
crash are requeued. `PIPELINE_SYNC=true` runs the pipeline inline (used by tests and the demo seed).

## Security

- JWT access (30 min) + refresh (7 days) tokens, HS256, `sub` + `role` + `type` claims; a refresh
  token is rejected on API calls because the expected type is checked.
- bcrypt hashes with an explicit 72-byte limit; identical error for unknown account and wrong
  password.
- Capability matrix in `app/core/rbac.py`, enforced per route, plus resource-level ownership checks
  that return 403 without revealing whether another institution's application exists.
- Audit middleware writes one row per state-changing request (actor, action, entity, status, IP).
- Uploads are sniffed by magic bytes, size-capped while streaming, and hashed; identical bytes in
  the same application are treated as an idempotent replay.
- Responses that carry personal or document data are `Cache-Control: no-store` / `private`.
