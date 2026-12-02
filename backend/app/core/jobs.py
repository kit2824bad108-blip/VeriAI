from __future__ import annotations

"""In-process job execution for the modular monolith.

The fixed stack has no broker, so jobs live in PostgreSQL (document_processing_jobs)
and a small pool of threads claims them. Startup requeues rows that were RUNNING
when the process died, so a restart never strands a document.
"""

import logging
import threading
import time
from datetime import UTC

from sqlalchemy import select, update

from app.config import settings
from app.database import SessionLocal
from app.models.document import Document
from app.models.enums import DocumentStatus, JobStatus
from app.models.job import DocumentProcessingJob

logger = logging.getLogger("veriai.jobs")

_stop = threading.Event()
_threads: list[threading.Thread] = []


def enqueue_or_process(document_id: int) -> None:
    if settings.pipeline_sync:
        run_job_for_document(document_id)
    # Otherwise the worker pool picks the QUEUED row up.


def claim_job() -> int | None:
    """Atomically claim one queued job. Safe across threads and processes."""
    with SessionLocal() as db:
        job_id = db.scalar(
            select(DocumentProcessingJob.id)
            .where(DocumentProcessingJob.status == JobStatus.QUEUED)
            .order_by(DocumentProcessingJob.id)
            .limit(1)
        )
        if job_id is None:
            return None
        result = db.execute(
            update(DocumentProcessingJob)
            .where(
                DocumentProcessingJob.id == job_id,
                DocumentProcessingJob.status == JobStatus.QUEUED,
            )
            .values(
                status=JobStatus.RUNNING,
                attempts=DocumentProcessingJob.attempts + 1,
                stage="starting",
            )
        )
        db.commit()
        return job_id if result.rowcount == 1 else None


def run_job_for_document(document_id: int) -> None:
    with SessionLocal() as db:
        job = db.scalar(
            select(DocumentProcessingJob)
            .where(DocumentProcessingJob.document_id == document_id)
            .order_by(DocumentProcessingJob.id.desc())
            .limit(1)
        )
        if job is None:
            return
        job.status = JobStatus.RUNNING
        job.attempts += 1
        db.commit()
        job_id = job.id
    execute_job(job_id)


def execute_job(job_id: int) -> None:
    from app.core.pipeline_runner import process_document_job

    started = time.perf_counter()
    try:
        process_document_job(job_id)
    except Exception as exc:  # pragma: no cover - exercised by failure tests
        logger.exception("Job %s failed", job_id)
        with SessionLocal() as db:
            job = db.get(DocumentProcessingJob, job_id)
            if job is not None:
                job.status = JobStatus.FAILED
                job.error = f"{type(exc).__name__}: {exc}"[:2000]
                job.finished_at = _now()
                job.duration_ms = int((time.perf_counter() - started) * 1000)
                document = db.get(Document, job.document_id)
                if document is not None:
                    document.status = DocumentStatus.FAILED
                db.commit()


def _now():
    from datetime import datetime

    return datetime.now(UTC)


def _worker_loop() -> None:
    while not _stop.is_set():
        job_id = claim_job()
        if job_id is None:
            _stop.wait(0.5)
            continue
        execute_job(job_id)


def requeue_interrupted_jobs() -> int:
    with SessionLocal() as db:
        result = db.execute(
            update(DocumentProcessingJob)
            .where(DocumentProcessingJob.status == JobStatus.RUNNING)
            .values(status=JobStatus.QUEUED, stage="requeued")
        )
        db.commit()
        return result.rowcount or 0


def start_workers() -> None:
    requeued = requeue_interrupted_jobs()
    if requeued:
        logger.warning("Requeued %s interrupted processing job(s)", requeued)
    if settings.pipeline_sync or settings.pipeline_workers <= 0:
        return
    _stop.clear()
    for index in range(settings.pipeline_workers):
        thread = threading.Thread(target=_worker_loop, name=f"veriai-worker-{index}", daemon=True)
        thread.start()
        _threads.append(thread)
    logger.info("Started %s document processing worker(s)", len(_threads))


def stop_workers() -> None:
    _stop.set()
    for thread in _threads:
        thread.join(timeout=2)
    _threads.clear()
