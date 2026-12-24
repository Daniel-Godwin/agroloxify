"""Shared pytest fixtures and light stubs.

The verification engine test is a pure-logic unit test — importing
`app.domains.verification.models` normally pulls SQLAlchemy + GeoAlchemy2.
For unit tests we stub the enum so the test can run without the DB stack.

Integration tests (in tests/integration/) do NOT use this stub.
"""

import os
import sys
import types
from datetime import UTC, datetime
from enum import StrEnum

import pytest

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify")
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)


def _install_verification_models_stub() -> None:
    if "app.domains.verification.models" in sys.modules:
        return
    mod = types.ModuleType("app.domains.verification.models")

    class VerificationStatus(StrEnum):
        GREEN = "green"
        AMBER = "amber"
        RED = "red"

    class VerificationSubjectType(StrEnum):
        ACTIVITY = "activity"
        EXPENSE = "expense"
        HARVEST = "harvest"

    mod.VerificationStatus = VerificationStatus
    mod.VerificationSubjectType = VerificationSubjectType
    sys.modules["app.domains.verification.models"] = mod


_install_verification_models_stub()


@pytest.fixture(autouse=True)
def rate_limit_counts(request, monkeypatch):
    """Keep rate limit counts in memory, unless a test is marked `real_rate_limits`."""
    if request.node.get_closest_marker("real_rate_limits"):
        return None
    from app.core import rate_limit

    counts: dict[str, tuple[int, datetime]] = {}

    async def count_hit(key, window):
        hits, expires_at = counts.get(key, (0, datetime.now(UTC) + window))
        counts[key] = (hits + 1, expires_at)
        return counts[key]

    async def forget(key):
        counts.pop(key, None)

    monkeypatch.setattr(rate_limit, "_count_hit", count_hit)
    monkeypatch.setattr(rate_limit, "_forget", forget)
    return counts


@pytest.fixture(autouse=True)
def quick_password_hashes(monkeypatch):
    """bcrypt is slow on purpose. The fewest rounds it allows keep tests fast."""
    from app.core import security

    monkeypatch.setattr(security, "_BCRYPT_ROUNDS", 4)
