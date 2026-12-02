# VeriAI — regulatory document verification, locally

VeriAI checks an institution's approval application pack (registration, fire safety, faculty,
infrastructure, building, affidavit and financial documents) and produces an evidence-linked report
for a human reviewer. It runs entirely on a local CPU: no cloud OCR, no LLM, no external API, no
PyTorch, and no AICTE integration.

> **Decision support only.** VeriAI does not certify authenticity or legal compliance. A QR code is
> treated as a claim that requires issuer confirmation. A signature is reported as present but
> unverified, never as valid. Only a human officer's review decision changes an application's status.

## What it does

- Ingests PDF/PNG/JPEG uploads, keeps originals immutable, and processes them with PyMuPDF and
  RapidOCR (offline models).
- Classifies each document into one of seven categories and extracts certificate numbers,
  institution names, faculty counts and issue/expiry dates with page + bounding box.
- Runs cross-document validation (name/date/certificate conflicts, faculty counts, missing fields,
  exact and near duplicates, PDF metadata anomalies, image tamper signal, Isolation Forest anomaly
  score, readability) and 14 versioned compliance rules across seven regulatory categories.
- Emits findings labelled `RULE`, `MODEL` or `OCR`; every finding carries evidence or an explicit
  absence pointer. A finding without evidence fails a unit test and is rejected by the guard.
- Lets an officer review, decide, and download a ReportLab PDF containing the evidence trail, rule
  versions and the audit log.
- Audits every state-changing request and enforces a role capability matrix.

## Stack

FastAPI + SQLAlchemy 2 + Alembic + Pydantic v2 on Python 3.11; PostgreSQL 16 in production, SQLite
for development/tests; React 18 + TypeScript + Vite + Tailwind + Recharts; ReportLab; Nginx; Docker
Compose; GitHub Actions.

## Quick start

### Docker (PostgreSQL 16)

```bash
cp .env.example .env          # set a strong SECRET_KEY
docker compose up --build     # http://localhost:8080
```

The API container applies Alembic migrations on start. Uploads and reports persist in the
`veriai_storage` volume, PostgreSQL data in `veriai_pgdata`.

### Local, without Docker

```bash
# Backend
python -m venv .venv
.venv/Scripts/pip install -r requirements-dev.txt        # POSIX: .venv/bin/pip
PYTHONPATH=backend .venv/Scripts/python.exe -m alembic upgrade head
PYTHONPATH=backend .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (Node 22)
cd frontend && npm install && npm run dev                # http://127.0.0.1:5173
```

Generate the corpus and seed a demo workspace (three applications with processed documents,
findings and one PDF report):

```bash
python datasets/synthetic/generate.py --count 400 --seed 42
PYTHONPATH=backend python database/seed/seed_demo.py
```

Demo accounts (password `DemoPass1`):

| Role | Email |
| --- | --- |
| Institution | registrar@alpha.edu, registrar@beta.edu, registrar@gamma.edu |
| Officer | officer@veriai.gov |
| Admin | admin@veriai.gov |

## Verification

```bash
pytest backend/tests                 # unit + integration + ml guards
cd frontend && npm run test          # Vitest + React Testing Library
PYTHONPATH=backend python -m ml.evaluation.run_all   # regenerates docs/testing_report.md
```

Status on this machine: **50 backend tests passed** (also re-run against a portable PostgreSQL 16.4
server after `alembic upgrade head`), **7 frontend tests passed**, TypeScript `tsc --noEmit` clean.
Docker Compose is delivered but was **not executed here** (no Docker on this machine).

### Measured results (400 synthetic documents, 57 applications)

Full tables, sample sizes and gaps: [`docs/testing_report.md`](docs/testing_report.md).

| Area | Result | Target |
| --- | --- | --- |
| OCR CER, readable scans | 0.085 mean | ≤ 0.10 ✓ |
| Field extraction F1, digital / scanned | 1.000 / 1.000 | ≥ 0.85 / ≥ 0.70 ✓ |
| Classification, readable docs | accuracy 0.985, macro-F1 0.985 | ≥ 0.90 ✓ |
| Exact duplicate precision / recall | 1.000 / 1.000 | recall 1.00 ✓ |
| Compliance rule accuracy | 1.000 (798 evaluations) | 1.00 ✓ (deterministic regression guard) |
| Validation findings | P 0.724 / R 0.900 / F1 0.802 | reported per scenario |
| Anomaly model | P 0.912 / R 0.089 / FPR 0.060 | FPR ≤ 0.10 ✓, low recall disclosed |
| Processing time | 0.387 s/doc mean; 1.8–2.2 s per scan | local CPU only |

Every number comes from a script in `backend/ml/evaluation`; none is hand-written.

## Repository layout

```
backend/
  app/            API, auth/RBAC/audit, storage, jobs, rules sync, analysis adapters
  document_ai/    text layer, OCR, preprocessing, classification, extraction
  validation/     evidence guard, consistency, duplicates, anomalies
  compliance/     rule loader, engine, versioned JSON rules
  explainability/ QR decode + issuer registry, signature presence
  reporting/      report assembly + ReportLab PDF
  ml/evaluation/  corpus predictions, metrics, testing report generator
  tests/          unit, integration, ml
database/         migrations (Alembic), seed
datasets/         corpus generator, annotations, processed cache
docs/             architecture, api, ai_ml_methodology, deployment_guide, testing_report, decisions
frontend/         React client
nginx/            reverse proxy config for compose
.github/          CI workflow
```

## Documentation

- [Architecture](docs/architecture.md) — request path, invariants, data model, security
- [API](docs/api.md) — endpoints, envelopes, RBAC matrix, examples
- [AI/ML methodology](docs/ai_ml_methodology.md) — pipeline, checks, model, evaluation protocol
- [Testing report](docs/testing_report.md) — measured tables and known gaps
- [Deployment guide](docs/deployment_guide.md) — compose, bare metal, config, hardening
- [Decisions](docs/decisions.md) — every deviation and trade-off, one line each

## Known limitations

- Evaluation is synthetic-only; real scanner and phone-camera artefacts are not represented.
- Anomaly detection has low recall on seeded defects; it is a baseline with a measured FPR.
- Tamper detection is a heuristic that did not detect the seeded splice (recall 0, disclosed).
- Near-duplicate recall is unmeasured because the corpus seeds no near-duplicate pairs.
- Signature verification is de-scoped; QR content is a claim, not proof.
- Rate limiting is per-process; a multi-worker deployment needs a shared counter.
- Compliance thresholds are configurable placeholders, not official norms.
