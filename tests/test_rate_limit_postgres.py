"""Rate limit counts in a real Postgres. Skipped where there is none."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import asyncpg
import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core import db, rate_limit
from app.core.config import settings
from app.core.exceptions import RateLimitedError

pytestmark = pytest.mark.real_rate_limits


SCHEMA = "rate_limit_test"


@pytest.fixture
async def table(monkeypatch):
    """The table in a schema of its own, so real counts are never touched. Only on
    this computer: a developer's .env may point at the live database."""
    url = make_url(settings.database_url)
    if url.host not in {"localhost", "127.0.0.1"}:
        pytest.skip("Not a local database")
    engine = create_async_engine(
        url, connect_args={"server_settings": {"search_path": SCHEMA}}
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
            await conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
            await conn.run_sync(rate_limit.RateLimit.__table__.create)
    except (OSError, SQLAlchemyError, asyncpg.PostgresError) as e:
        await engine.dispose()
        pytest.skip(f"No Postgres: {type(e).__name__}")
    monkeypatch.setattr(db, "async_session_factory", async_sessionmaker(engine))
    yield
    async with engine.begin() as conn:
        await conn.execute(text(f"DROP SCHEMA {SCHEMA} CASCADE"))
    await engine.dispose()


async def _allowed(subject: str, window: timedelta) -> bool:
    try:
        await rate_limit.hit("test", subject, limit=5, window=window)
    except RateLimitedError:
        return False
    return True


async def test_parallel_hits_all_count(table) -> None:
    results = await asyncio.gather(
        *(_allowed("ada", timedelta(minutes=1)) for _ in range(20))
    )
    assert sum(results) == 5
    assert await _allowed("someone else", timedelta(minutes=1))


async def test_expiry_and_clearing_start_again(table, monkeypatch) -> None:
    monkeypatch.setattr(rate_limit, "_CLEANUP_CHANCE", 1)
    brief = timedelta(milliseconds=300)
    for _ in range(6):
        last = await _allowed("ada", brief)
    assert not last
    await asyncio.sleep(0.4)
    assert await _allowed("ada", timedelta(minutes=1))

    for _ in range(5):
        last = await _allowed("ada", timedelta(minutes=1))
    assert not last
    await rate_limit.clear("test", "ada")
    assert await _allowed("ada", timedelta(minutes=1))
