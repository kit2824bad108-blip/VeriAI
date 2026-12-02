from __future__ import annotations

import logging
from typing import Any

import jwt
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.config import settings
from app.database import SessionLocal
from app.models.audit import AuditLog

logger = logging.getLogger("veriai.audit")

_STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}
_VERBS = {"POST": "create", "PUT": "update", "PATCH": "update", "DELETE": "delete"}
_SKIP_ROUTE_SUFFIXES = ("/health",)


def record_audit(
    db: Session,
    action: str,
    *,
    user_id: int | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    application_id: int | None = None,
    status_code: int | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    detail: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        application_id=application_id,
        status_code=status_code,
        ip_address=ip_address,
        user_agent=(user_agent or "")[:255] or None,
        detail=detail,
    )
    db.add(entry)
    db.flush()
    return entry


def _action_for(method: str, route_path: str) -> str:
    tail = route_path.removeprefix(settings.api_prefix).strip("/")
    resource = tail.split("/")[0] if tail else "root"
    return f"{resource}.{_VERBS.get(method, method.lower())}"


def _user_id_from_request(request: Request) -> int | None:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    token = header.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
        return int(payload["sub"]) if payload.get("sub") else None
    except (jwt.PyJWTError, ValueError):
        return None


class AuditMiddleware(BaseHTTPMiddleware):
    """Appends an audit row for every state-changing request, success or failure.

    Auditing happens after the response so the status code is recorded, and in a
    separate session so a rolled-back request still leaves a trail.
    """

    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        if request.method not in _STATE_CHANGING or not request.url.path.startswith(
            settings.api_prefix
        ):
            return response
        route_path = request.scope.get("route").path if request.scope.get("route") else request.url.path
        if route_path.endswith(_SKIP_ROUTE_SUFFIXES):
            return response

        # Endpoints that create resources (whose ids are unknown before the request)
        # attach hints on request.state; everything else is derived from the URL.
        path_params = request.path_params
        entity_id = _as_int(getattr(request.state, "audit_entity_id", None))
        if entity_id is None:
            if "document_id" in path_params:
                entity_id = _as_int(path_params["document_id"])
            elif "application_id" in path_params:
                entity_id = _as_int(path_params["application_id"])
            elif "id" in path_params:
                entity_id = _as_int(path_params["id"])

        application_id = _as_int(getattr(request.state, "audit_application_id", None))
        if application_id is None:
            application_id = _as_int(path_params.get("application_id"))
        if application_id is None and "application_id" in request.query_params:
            application_id = _as_int(request.query_params.get("application_id"))

        try:
            with SessionLocal() as db:
                record_audit(
                    db,
                    _action_for(request.method, route_path),
                    user_id=_user_id_from_request(request),
                    entity_type=route_path.removeprefix(settings.api_prefix).strip("/").split("/")[0]
                    or None,
                    entity_id=entity_id,
                    application_id=application_id,
                    status_code=response.status_code,
                    ip_address=request.client.host if request.client else None,
                    user_agent=request.headers.get("user-agent"),
                    detail={"method": request.method, "path": request.url.path},
                )
                db.commit()
        except Exception:  # pragma: no cover - audit must never break the API
            logger.exception("Failed to write audit entry for %s %s", request.method, route_path)
        return response


def _as_int(value: object) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None
