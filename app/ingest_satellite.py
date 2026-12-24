"""Collect new satellite readings for every active plot, then exit.

Run from the project folder: python -m app.ingest_satellite [--days 7]

GitHub Actions runs this every night (.github/workflows/satellite.yml), so no
always-on worker or Redis is needed. It covers the last few days rather than
only today, so a night that was missed, or an image that was published late, is
picked up by the next run. Images that are already stored are skipped, except
where a plot's outline has changed: all its readings are then measured again.
A plot that is new gets its past year too, once.

Exits with an error if the satellite service failed for any plot, so the run
shows as failed. The repository is public and so are its run logs: print counts
only, never farm details.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta

from app.core.db import async_session_factory, engine
from app.domains.satellite.models import SatelliteSource
from app.domains.satellite.service import IngestResult, SatelliteIngestService

DEFAULT_DAYS = 7
# A new plot starts with its past year, so that its owner sees a season at once.
HISTORY_DAYS = 400


async def ingest_recent_days(today: date, days: int) -> dict[str, int]:
    """Collect the last `days` days of every active plot, and count the outcomes."""
    counts = {"plots": 0, "readings": 0, "radar": 0, "remeasured": 0, "failed": 0}
    async with async_session_factory() as session:
        service = SatelliteIngestService(session)

        async def save(results: AsyncIterator[IngestResult], *, remeasuring: bool = False) -> None:
            async for result in results:
                if result.written:
                    # After every image, so that a later failure can't undo it.
                    await session.commit()
                    radar = result.source == SatelliteSource.SENTINEL_1
                    counts["remeasured" if remeasuring else "radar" if radar else "readings"] += 1
                elif result.reason == "provider_error":
                    counts["failed"] += 1

        await save(service.remeasure_changed_plots(), remeasuring=True)
        for plot in await service.active_plots():
            counts["plots"] += 1
            window = days if plot.history_collected else max(days, HISTORY_DAYS)
            failed_before = counts["failed"]
            await save(
                service.ingest_plot(plot, start=today - timedelta(days=window - 1), end=today)
            )
            if counts["failed"] == failed_before:  # else try the rest again next time
                plot.history_collected = True
                await session.commit()
        await session.commit()
    return counts


async def _run(days: int) -> dict[str, int]:
    try:
        return await ingest_recent_days(datetime.now(UTC).date(), days)
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect new satellite readings.")
    parser.add_argument("--days", type=int, default=DEFAULT_DAYS, choices=range(1, 401),
                        metavar="1-400", help="how many days back to check")
    counts = asyncio.run(_run(parser.parse_args().days))
    print(
        f"Active plots: {counts['plots']}. New readings saved: {counts['readings']}. "
        f"Radar passes saved: {counts['radar']}. "
        f"Measured again on a changed outline: {counts['remeasured']}. "
        f"Satellite service failures: {counts['failed']}."
    )
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
