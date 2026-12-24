"""Password reset and email check over HTTP, with users and email replaced."""

from __future__ import annotations

import json
import re
from datetime import timedelta

import httpx
import pytest

from app.core import email as email_module
from app.core.config import settings
from app.core.security import create_email_token
from app.domains.users.repository import UserRepository
from tests.test_account_safety import PASSWORD, _login, client, owner  # noqa: F401

NEW = "a-brand-new-password"


class _Session:
    async def flush(self) -> None: ...


@pytest.fixture
def outbox(monkeypatch, owner, client):  # noqa: F811
    from app.core import db
    from app.main import app

    app.dependency_overrides[db.get_session] = _Session
    monkeypatch.setattr(settings, "resend_api_key", "key")
    monkeypatch.setattr(settings, "email_from", "Agroloxify <a@example.com>")
    monkeypatch.setattr(settings, "web_app_url", "https://web.example/")

    async def by_email(self, email: str):
        return owner if email.lower() == owner.email else None

    async def get(self, user_id):
        return owner if user_id == owner.id else None

    monkeypatch.setattr(UserRepository, "get_by_email", by_email)
    monkeypatch.setattr(UserRepository, "get_for_update", get)

    sent: list[dict] = []

    def handle(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer key"
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "1"})

    transport = httpx.MockTransport(handle)
    real = httpx.AsyncClient
    monkeypatch.setattr(
        email_module.httpx, "AsyncClient", lambda **kw: real(transport=transport, **kw)
    )
    return sent


def _token(message: dict, path: str) -> str:
    return re.search(rf"https://web\.example{path}#token=(\S+)", message["text"])[1]


async def test_reset_link_works_once_and_ends_earlier_sign_ins(
    client, owner, outbox  # noqa: F811
) -> None:
    old = (await _login(client)).json()
    r = await client.post("/forgot-password", json={"email": "Ada@example.com"})
    assert r.status_code == 202
    assert outbox[0]["to"] == ["ada@example.com"]
    # A paused account can be used again after a reset.
    for _ in range(11):
        await _login(client, "wrong")

    body = {"token": _token(outbox[0], "/reset-password"), "password": NEW}
    fresh = await client.post("/reset-password", json=body)
    assert fresh.status_code == 200
    assert owner.email_verified_at is not None
    assert (await _login(client)).status_code == 401
    assert (await _login(client, NEW)).status_code == 200

    async def refresh(tokens):
        payload = {"refresh_token": tokens["refresh_token"]}
        return (await client.post("/refresh", json=payload)).status_code

    assert await refresh(old) == 401
    assert await refresh(fresh.json()) == 200
    again = await client.post("/reset-password", json=body)
    assert again.status_code == 422
    assert again.json()["message"] == "This link has expired or was already used."


async def test_unknown_address_gets_the_same_answer_and_no_email(
    client, outbox  # noqa: F811
) -> None:
    known = await client.post("/forgot-password", json={"email": "ada@example.com"})
    unknown = await client.post("/forgot-password", json={"email": "no@example.com"})
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert len(outbox) == 1


async def test_reset_emails_per_account_are_limited(client, outbox) -> None:  # noqa: F811
    codes = [
        (await client.post("/forgot-password", json={"email": "ada@example.com"})).status_code
        for _ in range(4)
    ]
    assert codes == [202, 202, 202, 429]
    assert len(outbox) == 3


async def test_reset_says_so_when_email_is_not_set_up(client) -> None:  # noqa: F811
    r = await client.post("/forgot-password", json={"email": "ada@example.com"})
    assert r.status_code == 503


async def test_email_check(client, owner, outbox) -> None:  # noqa: F811
    bearer = {"Authorization": f"Bearer {(await _login(client)).json()['access_token']}"}
    assert owner.email_check_pending
    await client.post("/resend-verification", headers=bearer)
    token = _token(outbox[0], "/verify-email")

    # The weaker link must not set a password.
    r = await client.post("/reset-password", json={"token": token, "password": NEW})
    assert r.status_code == 422
    assert (await client.post("/verify-email", json={"token": token})).status_code == 200
    assert not owner.email_check_pending
    await client.post("/resend-verification", headers=bearer)
    assert len(outbox) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"ttl": timedelta(seconds=-1)},
        {"email": "earlier@example.com"},
        {"token_version": 5},
        {"purpose": "access"},
    ],
)
async def test_bad_links_are_refused(client, owner, outbox, change) -> None:  # noqa: F811
    claims = {
        "user_id": owner.id,
        "email": owner.email,
        "purpose": "reset_password",
        "token_version": 0,
        "ttl": timedelta(hours=1),
    }
    token = create_email_token(**(claims | change))
    r = await client.post("/reset-password", json={"token": token, "password": NEW})
    assert r.status_code == 422
    assert (await _login(client, PASSWORD)).status_code == 200
