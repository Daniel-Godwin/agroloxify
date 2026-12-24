"""Owner sign-up over HTTP, with the database replaced."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import httpx
import pytest
from sqlalchemy.exc import IntegrityError

from app.core import db
from app.domains.users.repository import UserRepository
from app.main import app

SIGN_UP = {
    "email": "Ada@Example.com",
    "full_name": " Ada Obi ",
    "password": "a-long-password",
}


@pytest.fixture
def client():
    yield httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
    app.dependency_overrides.clear()


async def test_simultaneous_duplicate_sign_up_is_a_conflict(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The email check passes, then the unique index refuses the insert."""

    async def no_match(self, email: str):
        return None

    async def refused(self, user):
        assert user.email == "ada@example.com"
        assert user.full_name == "Ada Obi"
        raise IntegrityError("INSERT", {}, Exception("duplicate key"))

    monkeypatch.setattr(UserRepository, "get_by_email", no_match)
    monkeypatch.setattr(UserRepository, "add", refused)
    app.dependency_overrides[db.get_session] = lambda: None

    r = await client.post("/api/v1/auth/register", json=SIGN_UP)
    assert r.status_code == 409
    assert r.json()["message"] == "An account with this email already exists"


async def test_new_rows_are_committed_before_the_reply_is_sent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The web app signs a new owner in as soon as sign-up answers."""
    events: list[str] = []

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return None

        async def commit(self):
            events.append("commit")

        async def rollback(self):
            events.append("rollback")

    async def no_match(self, email: str):
        return None

    async def add(self, user):
        user.id, user.created_at = uuid4(), datetime.now(UTC)
        return user

    monkeypatch.setattr(db, "async_session_factory", FakeSession)
    monkeypatch.setattr(UserRepository, "get_by_email", no_match)
    monkeypatch.setattr(UserRepository, "add", add)

    async def recording_app(scope, receive, send):
        async def recording_send(message):
            if message["type"] == "http.response.start":
                events.append(f"reply {message['status']}")
            await send(message)

        await app(scope, receive, recording_send)

    transport = httpx.ASGITransport(app=recording_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        await c.post("/api/v1/auth/register", json=SIGN_UP)

    assert events == ["commit", "reply 201"]
