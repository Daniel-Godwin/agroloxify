"""Collect new satellite readings for every active plot, then exit.

Run from the project folder: python -m app.ingest_satellite [--days 7]

GitHub Actions runs this every night (.github/workflows/satellite.yml), so no
always-on worker or Redis is needed. It covers the last few days rather than
only today, so a night that was missed, or an image that was published late, is
picked up by the next run. Images that are already stored are skipped, except
where a plot's outline has changed: all its readings are then measured again.

Exits with an error if the satellite service failed for any plot, so the run
shows as failed. The repository is public and so are its run logs: print counts
only, never farm details.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import UTC, date, datetime, timedelta

from app.core.db import async_session_factory, engine
from app.domains.satellite.service import SatelliteIngestService

DEFAULT_DAYS = 7


async def ingest_recent_days(today: date, days: int) -> dict[str, int]:
    """Ingest each of the last `days` days, oldest first, and count the outcomes."""
    async with async_session_factory() as session:
        redone = await SatelliteIngestService(session).remeasure_changed_plots()
        await session.commit()
    plots = written = 0
    failed = sum(r.reason == "provider_error" for r in redone)
    for age in reversed(range(days)):
        # One transaction per day: the "already stored" check of the next day has
        # to see these rows, and a later failure must not undo them.
        async with async_session_factory() as session:
            results = await SatelliteIngestService(session).ingest_all_active_plots(
                on_date=today - timedelta(days=age)
            )
            await session.commit()
        plots = len(results)
        written += sum(r.written for r in results)
        failed += sum(r.reason == "provider_error" for r in results)
    return {
        "plots": plots,
        "written": written,
        "remeasured": sum(r.written for r in redone),
        "failed": failed,
    }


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
        f"Active plots: {counts['plots']}. New readings saved: {counts['written']}. "
        f"Measured again on a changed outline: {counts['remeasured']}. "
        f"Satellite service failures: {counts['failed']}."
    )
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
