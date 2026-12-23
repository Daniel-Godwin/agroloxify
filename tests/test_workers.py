"""The worker must load every module it lists, and only schedule real tasks."""

from __future__ import annotations

import os

os.environ.setdefault("APP_SECRET_KEY", "test-secret-key-must-be-at-least-32-bytes-long")
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://x:y@localhost:5432/agroloxify"
)
os.environ.setdefault(
    "DATABASE_URL_SYNC", "postgresql+psycopg://x:y@localhost:5432/agroloxify"
)

from app.workers.celery_app import celery


def test_worker_loads_and_every_scheduled_task_exists() -> None:
    celery.loader.import_default_modules()  # what `celery worker` does at startup
    scheduled = {entry["task"] for entry in celery.conf.beat_schedule.values()}
    assert scheduled
    assert scheduled <= set(celery.tasks)
