from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import AuthError, ForbiddenError
from app.core.security import decode_token
from app.database import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise AuthError("Authentication required", code="missing_token")
    payload = decode_token(credentials.credentials, expected_type="access")
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise AuthError("User is not active", code="inactive_user")
    return user


def require_roles(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role.value not in roles:
            raise ForbiddenError(
                f"Requires one of roles: {', '.join(roles)}", code="role_denied"
            )
        return user

    return dependency


def require_capability(capability: str) -> Callable[..., User]:
    def dependency(user: User = Depends(get_current_user)) -> User:
        from app.core.rbac import require_capability as _require

        _require(user, capability)
        return user

    return dependency
