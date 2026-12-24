"""Rate limits for the public sign-in and sign-up endpoints.

Counts live in Postgres rather than in memory, so they survive a restart (the
free Render service sleeps when idle) and hold across several API processes.
They are written in their own transaction: a refused sign-in rolls back the
request's session, and its count must stay.

Keys are HMACs, so the table holds no email addresses or IP addresses.
"""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import math
import random
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import DateTime, Integer, String, case, delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from app.core import db
from app.core.config import settings
from app.core.exceptions import RateLimitedError

# Share of hits that also clear out expired rows.
_CLEANUP_CHANCE = 0.01


class RateLimit(db.Base):
    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )


def _key(action: str, subject: str) -> str:
    return hmac.new(
        settings.app_secret_key.encode(), f"{action}:{subject}".encode(), hashlib.sha256
    ).hexdigest()


async def _count_hit(key: str, window: timedelta) -> tuple[int, datetime]:
    """Add one hit in a single statement, so parallel requests all count."""
    now = datetime.now(UTC)
    expired = RateLimit.expires_at <= now
    stmt = insert(RateLimit).values(key=key, hits=1, expires_at=now + window)
    stmt = stmt.on_conflict_do_update(
        index_elements=[RateLimit.key],
        set_={
            "hits": case((expired, 1), else_=RateLimit.hits + 1),
            "expires_at": case(
                (expired, stmt.excluded.expires_at), else_=RateLimit.expires_at
            ),
        },
    ).returning(RateLimit.hits, RateLimit.expires_at)
    async with db.async_session_factory() as session:
        hits, expires_at = (await session.execute(stmt)).one()
        await session.commit()
        if random.random() < _CLEANUP_CHANCE:
            await session.execute(delete(RateLimit).where(RateLimit.expires_at <= now))
            await session.commit()
    return hits, expires_at


async def _forget(key: str) -> None:
    async with db.async_session_factory() as session:
        await session.execute(delete(RateLimit).where(RateLimit.key == key))
        await session.commit()


async def hit(action: str, subject: str, *, limit: int, window: timedelta) -> None:
    """Count one attempt. Raises once more than `limit` fall inside `window`."""
    hits, expires_at = await _count_hit(_key(action, subject), window)
    if hits > limit:
        seconds = max(1, math.ceil((expires_at - datetime.now(UTC)).total_seconds()))
        minutes = math.ceil(seconds / 60)
        raise RateLimitedError(
            f"Too many attempts. Try again in {minutes} "
            f"minute{'' if minutes == 1 else 's'}.",
            retry_after=seconds,
        )


async def clear(action: str, subject: str) -> None:
    await _forget(_key(action, subject))


def _network(address: str) -> str:
    """One IPv6 customer holds a whole /64, so count it as one address."""
    try:
        ip = ipaddress.ip_address(address.strip())
    except ValueError:
        return "unknown"
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return str(ip)


def client_address(request: Request) -> str:
    """The visitor's address, as far as it can be trusted.

    The web app calls this API from Vercel, so its requests all come from
    Vercel's addresses. It passes the visitor's own address along with a shared
    secret; without the right secret that header is ignored, because anyone can
    call this API directly. True-Client-IP is overwritten by Render.
    """
    secret = settings.web_proxy_secret
    sent = request.headers.get("x-web-proxy-secret", "")
    visitor = request.headers.get("x-visitor-ip")
    if secret and visitor and hmac.compare_digest(sent.encode(), secret.encode()):
        return _network(visitor)
    if settings.is_production and (ip := request.headers.get("true-client-ip")):
        return _network(ip)
    return _network(request.client.host if request.client else "")


async def hit_address(
    action: str, request: Request, *, limit: int, window: timedelta
) -> None:
    """Limit one visitor. Until the web app and API share a secret, all web
    visitors look like a few Vercel addresses, so the limit is ten times looser."""
    if not settings.web_proxy_secret:
        limit *= 10
    await hit(action, client_address(request), limit=limit, window=window)
