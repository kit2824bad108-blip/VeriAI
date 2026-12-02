from __future__ import annotations

import pytest
from app.core.errors import AuthError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_round_trip_and_salting():
    first = hash_password("CorrectHorse1")
    second = hash_password("CorrectHorse1")
    assert first != second  # salted
    assert verify_password("CorrectHorse1", first)
    assert not verify_password("wrong-password", first)


def test_password_longer_than_bcrypt_limit_is_rejected():
    with pytest.raises(ValueError):
        hash_password("x" * 73)


def test_access_and_refresh_tokens_are_not_interchangeable():
    access = create_access_token(7, "OFFICER")
    refresh = create_refresh_token(7, "OFFICER")
    assert decode_token(access, "access")["sub"] == "7"
    assert decode_token(refresh, "refresh")["role"] == "OFFICER"
    with pytest.raises(AuthError):
        decode_token(refresh, "access")
    with pytest.raises(AuthError):
        decode_token("not-a-token", "access")


def test_tampered_token_is_rejected():
    token = create_access_token(3, "INSTITUTION")
    with pytest.raises(AuthError):
        decode_token(token[:-2] + ("aa" if not token.endswith("aa") else "bb"), "access")
