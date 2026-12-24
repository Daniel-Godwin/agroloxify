"""Rate limit counts in a real Postgres. Skipped where there is none."""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest

from app.core import db, rate_limit
from app.core.exceptions import RateLimitedError

pytestmark = pytest.mark.real_rate_limits


@pytest.fixture
async def table():
    metadata, tables = db.Base.metadata, [rate_limit.RateLimit.__table__]
    try:
        async with db.engine.begin() as conn:
            await conn.run_sync(metadata.create_all, tables=tables)
    except Exception as e:
        await db.engine.dispose()
        pytest.skip(f"No Postgres: {type(e).__name__}")
    yield
    async with db.engine.begin() as conn:
        await conn.run_sync(metadata.drop_all, tables=tables)
    await db.engine.dispose()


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
