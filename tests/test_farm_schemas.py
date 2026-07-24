"""Unit tests for farm Pydantic schemas."""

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

from app.domains.farms.schemas import FarmCreate, FarmUpdate  # noqa: E402


def test_farm_create_accepts_minimal_payload() -> None:
    f = FarmCreate(name="Godwin Family Farm")
    assert f.name == "Godwin Family Farm"
    # Defaults appropriate for the primary Nigerian audience
    assert f.country == "NG"
    assert f.timezone == "Africa/Lagos"
    assert f.region is None


def test_farm_create_rejects_empty_name() -> None:
    with pytest.raises(ValidationError):
        FarmCreate(name="")


def test_farm_create_rejects_bad_country_code_length() -> None:
    # Country codes must be ISO alpha-2 (2 chars). Anything else is a mistake.
    with pytest.raises(ValidationError):
        FarmCreate(name="Test Farm", country="NGA")
    with pytest.raises(ValidationError):
        FarmCreate(name="Test Farm", country="N")


def test_farm_create_accepts_optional_region_and_timezone() -> None:
    f = FarmCreate(
        name="Test Farm",
        region="Kaduna",
        timezone="Africa/Lagos",
    )
    assert f.region == "Kaduna"


def test_farm_update_all_fields_optional() -> None:
    # An empty update payload is legal; the service just no-ops.
    u = FarmUpdate()
    assert u.name is None
    assert u.region is None
    assert u.timezone is None


def test_farm_update_rejects_empty_name_if_provided() -> None:
    with pytest.raises(ValidationError):
        FarmUpdate(name="")
