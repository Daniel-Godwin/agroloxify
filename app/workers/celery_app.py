"""Celery app + beat schedule.

Tasks are async wrappers around the same service classes used in the HTTP path.
Import them from `app/workers/*.py` and register with @celery.task decorators.
"""

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery = Celery(
    "agroloxify",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.workers.satellite",
        "app.workers.verification",
        "app.workers.notifications",
    ],
)

celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
)

# Beat schedule: daily satellite ingest at 03:00 UTC (~04:00 Lagos)
celery.conf.beat_schedule = {
    "satellite-ingest-daily": {
        "task": "workers.satellite.ingest_all_active_plots_today",
        "schedule": crontab(hour=3, minute=0),
    },
    "notifications-deliver-outbox": {
        "task": "workers.notifications.deliver_outbox",
        "schedule": crontab(minute="*/2"),
    },
}
