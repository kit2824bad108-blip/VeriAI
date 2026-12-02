FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# OpenCV headless still needs GL/glib at runtime; onnxruntime needs libgomp.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY backend ./backend
COPY database ./database
COPY datasets/synthetic ./datasets/synthetic
COPY datasets/annotations ./datasets/annotations
COPY alembic.ini .

RUN mkdir -p /app/storage/uploads /app/storage/processed /app/storage/reports

EXPOSE 8000

# Migrations are authoritative in containers; AUTO_CREATE_TABLES stays false.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
