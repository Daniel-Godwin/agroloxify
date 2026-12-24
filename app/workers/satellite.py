"""Celery tasks for satellite ingest."""

import asyncio
from collections.abc import Coroutine
from datetime import UTC, date, datetime
from typing import Any

from app.core.db import engine
from app.core.logging import log
from app.ingest_satellite import DEFAULT_DAYS, ingest_recent_days
from app.workers.celery_app import celery


def _run(coro: Coroutine[Any, Any, dict]) -> dict:
    """Run one task's coroutine in its own event loop.

    asyncpg connections belong to the loop that opened them, so the pool is
    emptied before the loop closes. Otherwise the next task in this worker
    process would pick up a connection tied to a dead loop and fail.
    """

    async def _with_cleanup() -> dict:
        try:
            return await coro
        finally:
            await engine.dispose()

    return asyncio.run(_with_cleanup())


async def _ingest_today() -> dict:
    today = datetime.now(UTC).date()
    return {"on_date": today.isoformat(), **await ingest_recent_days(today, DEFAULT_DAYS)}


@celery.task(name="workers.satellite.ingest_all_active_plots_today")
def ingest_all_active_plots_today() -> dict:
    result = _run(_ingest_today())
    log.info("satellite.ingest.completed", **result)
    return result


async def _ingest_for_date(iso_date: str) -> dict:
    counts = await ingest_recent_days(date.fromisoformat(iso_date), DEFAULT_DAYS)
    return {"on_date": iso_date, **counts}


@celery.task(name="workers.satellite.ingest_for_date")
def ingest_for_date(iso_date: str) -> dict:
    """Manual backfill of the week up to a date, from an endpoint or shell."""
    return _run(_ingest_for_date(iso_date))
