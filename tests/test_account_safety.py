"""Rate limits and long sign-ins over HTTP, with the users table replaced."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import httpx
import pytest

from app.core import db
from app.core.config import settings
from app.core.security import hash_password
from app.domains.users.models import User, UserRole
from app.domains.users.repository import UserRepository
from app.main import app

PASSWORD = "a-long-password"


@pytest.fixture
def owner(monkeypatch: pytest.MonkeyPatch) -> User:
    user = User(
        id=uuid4(),
        farm_id=None,
        email="ada@example.com",
        phone=None,
        full_name="Ada Obi",
        role=UserRole.OWNER,
        password_hash=hash_password(PASSWORD),
        language="en",
        whatsapp_opt_in=False,
        is_active=True,
        token_version=0,
        created_at=datetime.now(UTC),
    )

    async def by_identifier(self, identifier: str):
        return user if identifier.strip().lower() == user.email else None

    async def get(self, user_id):
        return user if user_id == user.id else None

    monkeypatch.setattr(UserRepository, "get_by_identifier", by_identifier)
    monkeypatch.setattr(UserRepository, "get", get)
    return user


@pytest.fixture
async def client():
    app.dependency_overrides[db.get_session] = lambda: None
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test/api/v1/auth"
    ) as c:
        yield c
    app.dependency_overrides.clear()


async def _login(client, password=PASSWORD, identifier="ada@example.com", **kwargs):
    return await client.post(
        "/login", json={"identifier": identifier, "password": password}, **kwargs
    )


async def test_eleventh_wrong_password_is_paused_even_if_right(client, owner) -> None:
    for _ in range(10):
        assert (await _login(client, "wrong")).status_code == 401
    # Another spelling of the same address is the same account.
    r = await _login(client, identifier=" ADA@example.com ")
    assert r.status_code == 429
    assert r.json()["message"] == "Too many attempts. Try again in 15 minutes."
    assert 0 < int(r.headers["Retry-After"]) <= 900


async def test_signing_in_clears_earlier_wrong_tries(client, owner) -> None:
    for _ in range(3):
        for _ in range(9):
            await _login(client, "wrong")
        assert (await _login(client)).status_code == 200


async def test_unknown_accounts_are_limited_the_same_way(client, owner) -> None:
    replies = [await _login(client, identifier="no@example.com") for _ in range(11)]
    assert [r.status_code for r in replies] == [401] * 10 + [429]


async def test_visitor_address_counts_only_with_the_secret(
    client, owner, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "web_proxy_secret", "s3cret")

    async def tries(n: int, ip: str, secret: str) -> int:
        headers = {"X-Visitor-IP": ip, "X-Web-Proxy-Secret": secret}
        for i in range(n):
            r = await _login(client, identifier=f"{ip}-{i}@example.com", headers=headers)
        return r.status_code

    assert await tries(30, "203.0.113.1", "s3cret") == 401
    assert await tries(1, "203.0.113.1", "s3cret") == 429
    assert await tries(1, "203.0.113.2", "s3cret") == 401
    # The rest of an IPv6 customer's block is the same visitor.
    assert await tries(30, "2001:db8::1", "s3cret") == 401
    assert await tries(1, "2001:db8::2", "s3cret") == 429
    # Guessing the secret does not buy a new address each time.
    await tries(15, "198.51.100.1", "wrong")
    assert await tries(16, "198.51.100.2", "wrong") == 429


async def test_sign_ups_are_limited(client, monkeypatch) -> None:
    async def taken(self, email: str):
        return object()

    monkeypatch.setattr(UserRepository, "get_by_email", taken)
    monkeypatch.setattr(settings, "web_proxy_secret", "s3cret")
    body = {"email": "a@example.com", "full_name": "A", "password": PASSWORD}
    replies = [await client.post("/register", json=body) for _ in range(6)]
    assert [r.status_code for r in replies] == [409] * 5 + [429]


async def test_refresh_token_works_until_sign_ins_are_ended(client, owner) -> None:
    tokens = (await _login(client)).json()
    refresh = {"refresh_token": tokens["refresh_token"]}
    bearer = {"Authorization": f"Bearer {tokens['access_token']}"}

    assert (await client.post("/refresh", json=refresh)).status_code == 200
    assert (await client.post("/reissue", headers=bearer)).status_code == 200
    # An access token cannot stand in for a refresh token.
    wrong = {"refresh_token": tokens["access_token"]}
    assert (await client.post("/refresh", json=wrong)).status_code == 401

    owner.token_version += 1
    assert (await client.post("/refresh", json=refresh)).status_code == 401
    assert (await client.post("/reissue", headers=bearer)).status_code == 401
