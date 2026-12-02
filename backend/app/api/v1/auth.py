from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import AuthError, ConflictError, ValidationError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.database import get_db
from app.dependencies import get_current_user
from app.models.enums import UserRole
from app.models.institution import Institution
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, RegisterRequest, TokenPair, UserOut

router = APIRouter(tags=["auth"])


def _token_pair(user: User) -> TokenPair:
    return TokenPair(
        access_token=create_access_token(user.id, user.role.value),
        refresh_token=create_refresh_token(user.id, user.role.value),
        expires_in=settings.access_token_minutes * 60,
    )


def _slug_code(name: str) -> str:
    base = "".join(ch for ch in name.upper() if ch.isalnum())[:12] or "INST"
    suffix = datetime.now(UTC).strftime("%y%m%d%H%M%S")
    return f"{base}-{suffix}"


@router.post("/auth/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> UserOut:
    """Self-registration creates an INSTITUTION account bound to an institution.

    OFFICER and ADMIN accounts are provisioned by an administrator (seed script)
    because regulatory roles must not be self-asserted.
    """
    existing = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing is not None:
        raise ConflictError("An account with this email already exists", code="email_taken")
    if not payload.institution_name:
        raise ValidationError(
            "institution_name is required for institution registration",
            details={"field": "institution_name"},
        )

    code = payload.institution_code or _slug_code(payload.institution_name)
    institution = db.scalar(select(Institution).where(Institution.code == code))
    if institution is None:
        institution = Institution(
            name=payload.institution_name.strip(),
            code=code.strip(),
            city=payload.city,
            state=payload.state,
        )
        db.add(institution)
        db.flush()

    user = User(
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=UserRole.INSTITUTION,
        institution_id=institution.id,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # pragma: no cover - race on unique email
        db.rollback()
        raise ConflictError("An account with this email already exists", code="email_taken") from exc
    db.refresh(user)
    return UserOut.model_validate(user)


@router.post("/auth/login", response_model=TokenPair)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenPair:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        # Same message for unknown account and bad password.
        raise AuthError("Invalid email or password", code="invalid_credentials")
    if not user.is_active:
        raise AuthError("Account is disabled", code="inactive_user")
    return _token_pair(user)


@router.post("/auth/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> TokenPair:
    claims = decode_token(payload.refresh_token, expected_type="refresh")
    user = db.get(User, int(claims["sub"]))
    if user is None or not user.is_active:
        raise AuthError("User is not active", code="inactive_user")
    return _token_pair(user)


@router.get("/users/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)
