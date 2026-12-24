"""The nightly command: covers missed days, keeps partial work, reports failures."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date
from types import SimpleNamespace

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

import pytest

from app import ingest_satellite as job


@pytest.fixture
def events(monkeypatch) -> list:
    """Replace the database and service; record ingests and commits in order."""
    seen: list = []

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc) -> None:
            return None

        async def commit(self) -> None:
            seen.append("commit")

    def result(source: str, written: bool, reason: str | None = None) -> SimpleNamespace:
        return SimpleNamespace(source=source, written=written, reason=reason)

    class FakeService:
        def __init__(self, session) -> None:
            pass

        async def remeasure_changed_plots(self):
            seen.append("remeasured")
            yield result("S2", True)

        async def active_plots(self) -> list[str]:
            return ["north", "south"]

        async def ingest_plot(self, plot: str, *, start: date, end: date):
            seen.append((plot, start, end))
            yield result("S2", False, "no_usable_image")
            yield result("S2", False, "provider_error")
            seen.append("saved")
            yield result("S1", True)

    monkeypatch.setattr(job, "async_session_factory", FakeSession)
    monkeypatch.setattr(job, "SatelliteIngestService", FakeService)
    return seen


async def test_each_image_is_committed_before_the_next(events) -> None:
    counts = await job.ingest_recent_days(date(2026, 12, 25), days=3)
    window = (date(2026, 12, 23), date(2026, 12, 25))
    assert events == [
        "remeasured", "commit",
        ("north", *window), "saved", "commit",
        ("south", *window), "saved", "commit",
        "commit",
    ]
    assert counts == {"plots": 2, "readings": 0, "radar": 2, "remeasured": 1, "failed": 2}


@pytest.mark.parametrize(("failed", "exit_code"), [(0, 0), (1, 1)])
def test_a_provider_failure_fails_the_run(monkeypatch, failed, exit_code) -> None:
    async def fake_run(days: int) -> dict[str, int]:
        return {"plots": 1, "readings": 0, "radar": 0, "remeasured": 0, "failed": failed}

    monkeypatch.setattr(job, "_run", fake_run)
    monkeypatch.setattr("sys.argv", ["ingest_satellite"])
    assert job.main() == exit_code


def test_job_loads_every_table_a_reading_points_to() -> None:
    # A fresh process, because other tests load the whole app into this one.
    code = (
        "import app.ingest_satellite\n"
        "from app.domains.satellite.models import SatelliteObservation as Row\n"
        "print(sorted(fk.column.table.name for fk in Row.__table__.foreign_keys))"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert done.stdout.strip() == "['farms', 'plots']", done.stderr
