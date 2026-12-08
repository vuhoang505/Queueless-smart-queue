from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery(
    "queueless",
    broker=settings.celery_broker_url or settings.redis_url,
    backend=settings.celery_result_backend or settings.redis_url,
    include=["app.workers.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_reject_on_worker_lost=True,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "relay-outbox": {"task": "queueless.relay_outbox", "schedule": 2.0},
        "expire-tickets": {"task": "queueless.expire_tickets", "schedule": 60.0},
        "scan-pending-notifications": {
            "task": "queueless.scan_pending_notifications",
            "schedule": 10.0,
        },
    },
)

