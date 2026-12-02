from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import applications, audit, auth, compliance, documents, reports, validation
from app.config import settings
from app.core.audit import AuditMiddleware
from app.core.errors import AppError
from app.core.rate_limit import RateLimitMiddleware
from app.database import SessionLocal, engine
from app.models import Base

logger = logging.getLogger("veriai")


def _envelope(status_code: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details or {}}},
    )


def create_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.ensure_dirs()
        if settings.auto_create_tables:
            Base.metadata.create_all(engine)
        from app.core.rules_seed import sync_rules

        with SessionLocal() as db:
            sync_rules(db)
        from app.core.jobs import start_workers, stop_workers

        start_workers()
        try:
            yield
        finally:
            stop_workers()

    app = FastAPI(
        title=f"{settings.app_name} API",
        version="0.1.0",
        description=(
            "Preliminary document validation and compliance checks. "
            "Decision support only: final decisions are recorded by authorized officers."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Idempotent-Replay"],
    )
    app.add_middleware(AuditMiddleware)
    app.add_middleware(
        RateLimitMiddleware, limit=settings.rate_limit_per_minute, window_seconds=60
    )

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return _envelope(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        fields = [
            {"loc": ".".join(str(part) for part in error.get("loc", [])), "message": error.get("msg", "")}
            for error in exc.errors()
        ]
        return _envelope(422, "validation_error", "Request validation failed", {"fields": fields})

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        codes = {401: "unauthorized", 403: "forbidden", 404: "not_found", 405: "method_not_allowed"}
        message = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return _envelope(exc.status_code, codes.get(exc.status_code, "http_error"), message)

    @app.exception_handler(Exception)
    async def handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:  # pragma: no cover
        logger.exception("Unhandled error", exc_info=exc)
        return _envelope(500, "internal_error", "An unexpected error occurred")

    api = APIRouter()
    api.include_router(auth.router)
    api.include_router(applications.router)
    api.include_router(documents.router)
    api.include_router(validation.router)
    api.include_router(compliance.router)
    api.include_router(reports.router)
    api.include_router(audit.router)

    @api.get("/health", tags=["meta"])
    def health() -> dict:
        return {
            "status": "ok",
            "app": settings.app_name,
            "environment": settings.environment,
            "version": "0.1.0",
        }

    app.include_router(api, prefix=settings.api_prefix)
    return app


app = create_app()
