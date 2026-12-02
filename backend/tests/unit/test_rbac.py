from __future__ import annotations

from types import SimpleNamespace

import pytest
from app.core.errors import ForbiddenError
from app.core.rbac import CAPABILITIES, can, ensure_application_access, require_capability
from app.models.enums import UserRole


def _user(role: UserRole, institution_id: int | None = 1):
    return SimpleNamespace(role=role, institution_id=institution_id)


def test_every_capability_grants_something():
    for capability, roles in CAPABILITIES.items():
        assert roles, f"{capability} has no roles"


def test_only_officers_and_admins_record_reviews():
    assert not can(_user(UserRole.INSTITUTION), "reviews:write")
    assert can(_user(UserRole.OFFICER), "reviews:write")
    assert can(_user(UserRole.ADMIN), "reviews:write")


def test_institutions_cannot_write_rules():
    with pytest.raises(ForbiddenError):
        require_capability(_user(UserRole.INSTITUTION), "rules:write")
    assert can(_user(UserRole.ADMIN), "rules:write")


def test_institution_cannot_touch_another_institutions_application():
    application = SimpleNamespace(institution_id=2)
    with pytest.raises(ForbiddenError):
        ensure_application_access(_user(UserRole.INSTITUTION, 1), application)
    ensure_application_access(_user(UserRole.OFFICER), application)


def test_institution_without_link_is_denied():
    with pytest.raises(ForbiddenError):
        ensure_application_access(_user(UserRole.INSTITUTION, None), SimpleNamespace(institution_id=1))
