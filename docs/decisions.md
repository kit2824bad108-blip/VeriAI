# Engineering decisions

One line per decision, in the order they were made. Deviations and measured gaps are recorded here
as well as in `testing_report.md`.

- Host Freebuff Sites cannot run FastAPI/PostgreSQL/Docker, so VeriAI ships as a Docker/local product; no Workers rewrite and no cloud deploy.
- Bootstrap the toolchain inside the project (uv → CPython 3.11 venv, portable Node 22) because the machine had no Python, Node, Docker or Postgres and no admin rights.
- SQLite is the default development/test database; PostgreSQL 16 is the compose target; Alembic migrations are dialect-portable (enums as VARCHAR + check, JSON columns).
- Keep one FastAPI app (modular monolith) with `document_ai`, `validation`, `compliance`, `explainability`, `reporting`, `ml` forbidden from importing `app.*`, enforced by `tests/unit/test_architecture.py`.
- Use integer primary keys and explicit indexes; store only metadata and paths in the database, never file bytes.
- JWT access (30 min) + refresh (7 days) with HS256 and a `type` claim; no revocation list because there is no session store in the fixed stack (documented limitation).
- bcrypt directly (not passlib) and reject passwords over 72 bytes instead of silently truncating.
- Self-registration creates INSTITUTION accounts only; OFFICER/ADMIN accounts are provisioned, because regulatory roles must not be self-asserted.
- RBAC is a declarative capability matrix plus resource-level ownership checks; cross-institution access returns 403 to avoid existence disclosure.
- Audit every state-changing request in middleware with a separate session, so rolled-back requests still leave a trail.
- Uploads are streamed to disk with a size cap, sniffed by magic bytes, hashed, and de-duplicated per application as an idempotent replay.
- Originals are immutable under `storage/uploads/<app>/<doc>/`, derived artifacts under `processed/`, PDFs under `reports/`; all downloads go through authenticated endpoints with path-traversal guards.
- No Celery/broker: jobs live in `document_processing_jobs` with atomic claiming and a small in-process thread pool; `RUNNING` rows are requeued on startup.
- OCR path renders at 300 DPI, caps the working image at 2000 px, deskews, median-filters and applies CLAHE; non-local means was removed after measuring 66 s/page.
- Document classification stays heuristic (keyword weights + layout) because it met the macro-F1 target; a trained model would need a new dependency and labelled data.
- Extraction deduplicates to one value per field name, preferring confidence then earliest page; every value keeps page, bbox, text, extractor and `extraction_version` (1.0.0).
- Date context is matched against an OCR-normalized compact form (`ValidUpTo`, `lssue`) plus the previous line, because OCR splits labels from values.
- Near-duplicate detection requires pHash distance ≤ 6 **and** text similarity ≥ 88, because page hashes of templated certificates collide across categories.
- Exact duplicates use SHA-256 and are reported CRITICAL with both document pointers.
- Metadata anomalies are deterministic heuristics (date ordering, future dates, producer/creator mismatch) reported as MODEL with confidence 0.6.
- Error-level analysis extracts the embedded raster at native resolution instead of a page render; the threshold (0.05) sits above the measured clean-scan ceiling (0.013), and the seeded splice is still not detected, so recall 0 is recorded as a gap.
- Isolation Forest uses 14 extraction-derived features, trains only on `valid`-scenario documents, and sets its threshold at the 5th percentile of a held-out healthy slice to fix the false-positive budget before measurement.
- Rules are JSON with schema_version, semver, effective dates and `threshold_basis` for every threshold; the database stores immutable versions and findings cite key + version.
- Compliance evaluation is a pure function over an `EvidenceBundle`; only `app/core/analysis.py` persists outcomes, keeping rules testable without a database.
- Seeded thresholds (e.g. faculty minimum 12) are explicitly illustrative placeholders, not AICTE norms.
- Every finding must have at least one evidence pointer; explicit absence uses page 0 and a null document so a missing document is still auditable.
- Only OFFICER/ADMIN review decisions change APPROVED/REJECTED; automated checks may move SUBMITTED to NEEDS_REVIEW but never decide.
- Signature verification is de-scoped: a signature dictionary is reported as `present_unverified`, absence as `absent`; QR payloads are claims that "require issuer confirmation", never proof.
- Reports are generated on demand and served as `latest.pdf` with a sha256; no report table was added because the specified schema has none.
- Synthetic corpus is 400 documents across 57 complete applications (7 documents each) plus explicit duplicate top-ups, with per-document and per-application ground truth.
- Scenario "name mismatch" uses a genuinely different institution name after measuring that near-homoglyph variants score above the 90/100 threshold and should legitimately pass.
- Benchmark all metrics from a cached pipeline run keyed by sha256 so every reported number comes from the same measured predictions.
- Frontend uses React 18 + Vite + Tailwind + React Router + Axios + Recharts, with normalized bbox overlays so evidence stays aligned at any render size.
- Rate limiting is configured (`RATE_LIMIT_PER_MINUTE`) but implemented as a per-process in-memory limiter, so multi-worker deployments need a shared store; recorded as a hardening gap.
