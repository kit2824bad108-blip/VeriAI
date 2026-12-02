from __future__ import annotations

from app.core.errors import ForbiddenError
from app.models.application import Application
from app.models.enums import ApplicationStatus, UserRole
from app.models.user import User

# Capability matrix. Kept declarative so the RBAC test suite can assert it exhaustively.
CAPABILITIES: dict[str, set[UserRole]] = {
    "applications:create": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "applications:read": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "applications:update": {UserRole.INSTITUTION, UserRole.ADMIN},
    "applications:delete": {UserRole.INSTITUTION, UserRole.ADMIN},
    "applications:submit": {UserRole.INSTITUTION},
    "documents:upload": {UserRole.INSTITUTION, UserRole.ADMIN},
    "documents:read": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "documents:delete": {UserRole.INSTITUTION, UserRole.ADMIN},
    "extraction:run": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "validation:run": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "compliance:run": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "reports:read": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "reports:generate": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "reviews:write": {UserRole.OFFICER, UserRole.ADMIN},
    "audit:read": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "rules:read": {UserRole.INSTITUTION, UserRole.OFFICER, UserRole.ADMIN},
    "rules:write": {UserRole.ADMIN},
    "users:read": {UserRole.ADMIN, UserRole.OFFICER},
}

EDITABLE_APPLICATION_STATUSES = {
    ApplicationStatus.DRAFT,
    ApplicationStatus.SUBMITTED,
    ApplicationStatus.NEEDS_REVIEW,
}


def can(user: User, capability: str) -> bool:
    return user.role in CAPABILITIES.get(capability, set())


def require_capability(user: User, capability: str) -> None:
    if not can(user, capability):
        raise ForbiddenError(
            f"Role {user.role.value} cannot perform {capability}", code="capability_denied"
        )


def ensure_application_access(user: User, application: Application) -> None:
    """Institutions may only touch their own applications; officers/admins review all."""
    if user.role in (UserRole.OFFICER, UserRole.ADMIN):
        return
    if user.institution_id is None or application.institution_id != user.institution_id:
        # Do not reveal existence of another institution's application.
        raise ForbiddenError("You do not have access to this application", code="not_application_owner")


def ensure_application_editable(application: Application) -> None:
    if application.status not in EDITABLE_APPLICATION_STATUSES:
        raise ForbiddenError(
            f"Application in status {application.status.value} is read-only",
            code="application_locked",
        )
