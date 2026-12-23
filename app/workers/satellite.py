"""Celery tasks for satellite ingest."""

import asyncio
from collections.abc import Coroutine
from datetime import UTC, date, datetime
from typing import Any

from app.core.db import async_session_factory, engine
from app.core.logging import log
from app.domains.satellite.service import SatelliteIngestService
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
    async with async_session_factory() as session:
        svc = SatelliteIngestService(session)
        results = await svc.ingest_all_active_plots(on_date=today)
        await session.commit()
    return {
        "on_date": today.isoformat(),
        "total": len(results),
        "written": sum(1 for r in results if r.written),
        "skipped": sum(1 for r in results if not r.written),
    }


@celery.task(name="workers.satellite.ingest_all_active_plots_today")
def ingest_all_active_plots_today() -> dict:
    result = _run(_ingest_today())
    log.info("satellite.ingest.completed", **result)
    return result


async def _ingest_for_date(iso_date: str) -> dict:
    on_date = date.fromisoformat(iso_date)
    async with async_session_factory() as session:
        svc = SatelliteIngestService(session)
        results = await svc.ingest_all_active_plots(on_date=on_date)
        await session.commit()
    return {"on_date": iso_date, "written": sum(1 for r in results if r.written)}


@celery.task(name="workers.satellite.ingest_for_date")
def ingest_for_date(iso_date: str) -> dict:
    """Manual backfill trigger — usable from a management endpoint or shell."""
    return _run(_ingest_for_date(iso_date))
