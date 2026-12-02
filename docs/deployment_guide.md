# Deployment guide

VeriAI is a FastAPI + PostgreSQL + React application. It is **not** deployable to a Workers-only
host (Cloudflare Pages/Workers cannot run Python, PostgreSQL or Docker). Supported targets are a
Linux VM with Docker, Docker Desktop on Windows/macOS, or a bare-metal Python deployment behind a
reverse proxy.

## 1. Docker Compose (recommended)

Requirements: Docker Engine/Desktop with Compose v2.

```bash
cp .env.example .env
# Set a long random SECRET_KEY in .env; the API refuses to start without it in compose.
docker compose up --build
```

Services:

| Service | Port | Notes |
| --- | --- | --- |
| `web` | 8080 | Nginx serving the built React app, proxying `/api/` to the API |
| `api` | internal 8000 | Runs `alembic upgrade head` then uvicorn with 2 pipeline workers |
| `db` | internal 5432 | PostgreSQL 16, data in the `veriai_pgdata` volume |

Uploads and reports live in the `veriai_storage` volume. Both volumes must be backed up together
with the database, or evidence pointers will dangle.

Seed demo data (optional):

```bash
docker compose exec api sh -c "PYTHONPATH=/app/backend python /app/database/seed/seed_demo.py"
```

The seed needs the corpus in `datasets/raw`; it is baked into the image from `datasets/synthetic`
only, so run the generator locally and rebuild, or mount `datasets/` if you want seeded documents.

## 2. Local development without Docker

This repository was developed on a machine without Python, Node or Docker; a portable toolchain was
bootstrapped into the project.

```bash
# backend (Python 3.11)
.tools/uv/uv.exe venv --python 3.11 .venv          # or: python -m venv .venv
.tools/uv/uv.exe pip install --python .venv/Scripts/python.exe -r requirements-dev.txt

.venv/Scripts/python.exe -m alembic upgrade head   # or rely on AUTO_CREATE_TABLES=true
PYTHONPATH=backend .venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# frontend (Node 22, or the bundled .tools/node)
cd frontend && npm install && npm run dev          # proxies /api to 127.0.0.1:8000
```

Open http://127.0.0.1:5173. The API docs are at http://127.0.0.1:8000/docs.

## 3. Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | dev placeholder | JWT signing key; must be long and random outside development |
| `DATABASE_URL` | SQLite file | `postgresql+psycopg://user:pass@host:5432/veriai` in production |
| `STORAGE_ROOT` | `./storage` | Document and report storage (outside the web root) |
| `ACCESS_TOKEN_MINUTES` / `REFRESH_TOKEN_DAYS` | 30 / 7 | Token lifetimes |
| `MAX_UPLOAD_MB` | 25 | Upload cap, enforced while streaming |
| `PIPELINE_WORKERS` | 2 | In-process processing threads |
| `PIPELINE_SYNC` | false | Run pipeline inline (tests/seed only) |
| `AUTO_CREATE_TABLES` | true (dev) | Set false in production; Alembic is authoritative |
| `RATE_LIMIT_PER_MINUTE` | 240 | Per-IP request budget (see `decisions.md`) |
| `CORS_ORIGINS` | localhost:5173 | Comma-separated allowed origins |

## 4. Production hardening checklist

- Set `ENVIRONMENT=production`, `AUTO_CREATE_TABLES=false`, a strong `SECRET_KEY`, and a database
  password that is not the compose demo value.
- Terminate TLS at a reverse proxy (Nginx, Caddy, Traefik). The compose Nginx serves HTTP only for
  local use; add certificates and HSTS before exposing it.
- Keep `storage/` off the web root (compose already does) and restrict filesystem permissions to the
  API user.
- Back up PostgreSQL and `storage/` on the same schedule.
- Officer and admin accounts must be provisioned deliberately (see `database/seed`); self-registration
  only creates institution accounts.
- Processing is CPU-bound; size `PIPELINE_WORKERS` to cores and expect roughly 2 s per scanned page.

## 5. Migrations

```bash
alembic upgrade head          # apply
alembic downgrade -1          # roll back one revision
alembic revision --autogenerate -m "change"
```

Migrations are dialect-portable: enums are stored as `VARCHAR` + check constraint
(`native_enum=False`), JSON uses SQLAlchemy `JSON`, and SQLite batch rendering is enabled for
development.

## 6. Troubleshooting

| Symptom | Cause / fix |
| --- | --- |
| `Cannot reach the API` in the UI | Backend not running, or Vite proxy target changed |
| Uploads return 415 | File is not PDF/PNG/JPEG by magic bytes, or is empty |
| Validation returns 409 | Documents are still queued/running; poll `/jobs/{document_id}` |
| OCR is very slow | Check the OCR working-image cap and whether non-local denoising was reintroduced |
| `SECRET_KEY` error from compose | `.env` missing or placeholder not replaced |
