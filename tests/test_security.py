"""Unit tests for password hashing and JWT round-trip.

Pure security-primitive tests — no DB, no HTTP.
"""

from __future__ import annotations

import os
from uuid import uuid4

# Ensure config imports succeed under pytest even if .env is absent.
os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import pytest  # noqa: E402

from app.core.exceptions import AuthenticationError  # noqa: E402
from app.core.security import (  # noqa: E402
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_password_hash_verifies_correct_password() -> None:
    hashed = hash_password("correct-horse-battery-staple")
    assert verify_password("correct-horse-battery-staple", hashed)


def test_password_hash_rejects_wrong_password() -> None:
    hashed = hash_password("secret")
    assert not verify_password("guess", hashed)


def test_password_hash_is_not_plaintext() -> None:
    plain = "another-strong-password"
    hashed = hash_password(plain)
    assert hashed != plain
    assert len(hashed) > 40


def test_hashing_is_salted_so_two_hashes_of_same_password_differ() -> None:
    a = hash_password("same-password")
    b = hash_password("same-password")
    assert a != b
    # But both verify
    assert verify_password("same-password", a)
    assert verify_password("same-password", b)


# ---------------- JWT ----------------

def test_access_token_round_trip_preserves_claims() -> None:
    user_id = uuid4()
    farm_id = uuid4()
    token = create_access_token(user_id=user_id, farm_id=farm_id, role="owner")
    payload = decode_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["farm_id"] == str(farm_id)
    assert payload["role"] == "owner"
    assert payload["typ"] == "access"


def test_access_token_supports_null_farm() -> None:
    """Owners who haven't created a farm yet get a token with farm_id=None."""
    token = create_access_token(user_id=uuid4(), farm_id=None, role="owner")
    payload = decode_token(token)
    assert payload["farm_id"] is None


def test_refresh_token_is_typed_and_carries_only_subject() -> None:
    user_id = uuid4()
    token = create_refresh_token(user_id=user_id)
    payload = decode_token(token)

    assert payload["sub"] == str(user_id)
    assert payload["typ"] == "refresh"
    # Refresh tokens deliberately do NOT carry farm_id or role.
    assert "farm_id" not in payload
    assert "role" not in payload


def test_expired_token_raises_authentication_error() -> None:
    # Negative TTL = already expired the moment it's issued
    token = create_access_token(
        user_id=uuid4(), farm_id=None, role="owner", ttl_minutes=-1
    )
    with pytest.raises(AuthenticationError):
        decode_token(token)


def test_malformed_token_raises_authentication_error() -> None:
    with pytest.raises(AuthenticationError):
        decode_token("this-is-not-a-jwt")


def test_access_token_accepts_string_role_from_hydrated_db_row() -> None:
    """Regression test: SQLAlchemy hydrates the role column as a plain string,
    not a UserRole enum. create_access_token must accept plain strings for role.
    Previously we called .value on it, which crashed at runtime."""
    token = create_access_token(user_id=uuid4(), farm_id=None, role="owner")
    payload = decode_token(token)
    assert payload["role"] == "owner"


def test_tampered_token_is_rejected() -> None:
    token = create_access_token(user_id=uuid4(), farm_id=None, role="owner")
    # Corrupt the signature segment (last of three dot-separated parts) by
    # replacing a chunk of characters so the signature can't possibly verify.
    header, body, sig = token.split(".")
    tampered = f"{header}.{body}.{'X' * len(sig)}"
    with pytest.raises(AuthenticationError):
        decode_token(tampered)
