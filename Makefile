PYTHON ?= python
PG_URL ?= postgresql+psycopg://veriai:veriai_local_only@localhost:5432/veriai

.PHONY: help install dev-api dev-web test test-backend test-frontend lint migrate seed corpus eval build up down

help:
	@echo "install      install backend and frontend dependencies"
	@echo "dev-api      run the API on 127.0.0.1:8000"
	@echo "dev-web      run the Vite dev server on 127.0.0.1:5173"
	@echo "test         run backend and frontend test suites"
	@echo "migrate      apply Alembic migrations"
	@echo "seed         create demo institutions, users, applications and documents"
	@echo "corpus       regenerate the 400-document synthetic corpus"
	@echo "eval         measure metrics and write docs/testing_report.md"
	@echo "build        typecheck and build the frontend"
	@echo "up / down    docker compose stack"

install:
	$(PYTHON) -m pip install -r requirements-dev.txt
	cd frontend && npm install

dev-api:
	$(PYTHON) -m uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000

dev-web:
	cd frontend && npm run dev

test: test-backend test-frontend

test-backend:
	$(PYTHON) -m pytest backend/tests -q

test-frontend:
	cd frontend && npm run test

lint:
	$(PYTHON) -m ruff check backend database || true

migrate:
	$(PYTHON) -m alembic upgrade head

seed:
	PYTHONPATH=backend $(PYTHON) database/seed/seed_demo.py

corpus:
	$(PYTHON) datasets/synthetic/generate.py --count 400 --seed 42

eval:
	PYTHONPATH=backend $(PYTHON) -m ml.evaluation.build_predictions
	PYTHONPATH=backend $(PYTHON) -m ml.evaluation.run_all

build:
	cd frontend && npm run build

up:
	docker compose up --build

down:
	docker compose down
