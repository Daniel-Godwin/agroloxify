"""Unit tests for user & auth Pydantic schemas.

These lock in the validation rules that stop garbage data at the HTTP boundary.
"""

from __future__ import annotations

import os

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import pytest  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.domains.users.schemas import (  # noqa: E402
    LoginRequest,
    OwnerRegister,
    ProvisionedUserCreate,
)


# ---------------- OwnerRegister ----------------

def test_owner_register_accepts_valid_payload() -> None:
    r = OwnerRegister(
        email="daniel@example.com",
        full_name="Daniel Godwin",
        password="a-strong-password",
    )
    assert r.email == "daniel@example.com"
    assert r.language == "en"


def test_owner_register_rejects_short_password() -> None:
    with pytest.raises(ValidationError):
        OwnerRegister(
            email="daniel@example.com",
            full_name="Daniel Godwin",
            password="short",
        )


def test_owner_register_rejects_bad_email() -> None:
    with pytest.raises(ValidationError):
        OwnerRegister(
            email="not-an-email",
            full_name="Daniel Godwin",
            password="a-strong-password",
        )


def test_owner_register_rejects_empty_name() -> None:
    with pytest.raises(ValidationError):
        OwnerRegister(
            email="daniel@example.com",
            full_name="",
            password="a-strong-password",
        )


# ---------------- ProvisionedUserCreate ----------------

def test_provision_worker_requires_email_or_phone() -> None:
    with pytest.raises(ValidationError):
        ProvisionedUserCreate(
            full_name="Musa",
            role="worker",
            password="worker-pw",
        )


def test_provision_worker_with_phone_only_is_valid() -> None:
    u = ProvisionedUserCreate(
        full_name="Musa",
        role="worker",
        phone="+2348012345678",
        password="worker-pw",
    )
    assert u.phone == "+2348012345678"
    assert u.email is None


def test_provision_normalises_phone_and_keeps_plus() -> None:
    u = ProvisionedUserCreate(
        full_name="Musa",
        role="worker",
        phone="+234 (801) 234-5678",
        password="worker-pw",
    )
    assert u.phone == "+2348012345678"


def test_provision_rejects_phone_with_only_letters() -> None:
    with pytest.raises(ValidationError):
        ProvisionedUserCreate(
            full_name="Musa",
            role="worker",
            phone="abc-def",
            password="worker-pw",
        )


def test_provision_rejects_owner_role() -> None:
    """Owners cannot be provisioned by other users; only self-signup makes owners."""
    with pytest.raises(ValidationError):
        ProvisionedUserCreate(
            full_name="Attacker",
            role="owner",  # type: ignore[arg-type]
            email="a@b.com",
            password="pw123",
        )


# ---------------- LoginRequest ----------------

def test_login_accepts_email_identifier() -> None:
    lr = LoginRequest(identifier="daniel@example.com", password="pw")
    assert lr.identifier == "daniel@example.com"


def test_login_accepts_phone_identifier() -> None:
    lr = LoginRequest(identifier="+2348012345678", password="pw")
    assert lr.identifier == "+2348012345678"


def test_login_rejects_empty_identifier() -> None:
    with pytest.raises(ValidationError):
        LoginRequest(identifier="", password="pw")
