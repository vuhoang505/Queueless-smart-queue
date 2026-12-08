from __future__ import annotations

import asyncio
import uuid
from collections.abc import Coroutine
from datetime import UTC, datetime
from typing import Any, TypeVar

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.redis import get_redis
from app.models.enums import TicketStatus
from app.models.operations import OutboxEvent
from app.models.queue import Ticket
from app.services.notifications import (
    DeliveryOutcome,
    deliver_notification,
    enqueue_notification,
    pending_notification_ids,
)
from app.services.outbox import publish_outbox_event_best_effort
from app.services.queue_common import append_ticket_event
from app.workers.celery_app import celery_app

TaskResult = TypeVar("TaskResult")


@celery_app.task(
    name="queueless.relay_outbox",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=5,
)
def relay_outbox() -> int:
    return _run_async_task(_relay_outbox())


def _run_async_task(coroutine: Coroutine[Any, Any, TaskResult]) -> TaskResult:
    async def runner() -> TaskResult:
        try:
            return await coroutine
        finally:
            redis = get_redis()
            if redis is not None:
                await redis.aclose()
                get_redis.cache_clear()
            # Celery invokes each synchronous task with a fresh asyncio loop. Disposing the
            # pool prevents asyncpg connections created on one loop from leaking into the next.
            await engine.dispose()

    return asyncio.run(runner())


@celery_app.task(
    name="queueless.scan_pending_notifications",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=5,
)
def scan_pending_notifications() -> int:
    """Find due rows and fan them out; delivery remains deduplicated by row locking/status."""
    notification_ids = _run_async_task(_pending_notifications())
    for notification_id in notification_ids:
        deliver_notification_task.delay(str(notification_id))
    return len(notification_ids)


async def _pending_notifications() -> list[uuid.UUID]:
    async with SessionLocal() as session, session.begin():
        return await pending_notification_ids(session)


@celery_app.task(
    bind=True,
    name="queueless.deliver_notification",
    max_retries=19,
)
def deliver_notification_task(self, notification_id: str) -> dict[str, Any]:
    """Deliver one row with bounded Celery and database-level retry accounting."""
    outcome = _run_async_task(_deliver_notification(uuid.UUID(notification_id)))
    if outcome.retry_after_seconds is not None and outcome.attempted:
        raise self.retry(
            exc=RuntimeError("Notification provider requested a bounded retry"),
            countdown=outcome.retry_after_seconds,
            max_retries=get_settings().notification_max_attempts - 1,
        )
    return {
        "notification_id": str(outcome.notification_id),
        "status": outcome.status.value,
        "attempted": outcome.attempted,
        "retry_after_seconds": outcome.retry_after_seconds,
    }


async def _deliver_notification(notification_id: uuid.UUID) -> DeliveryOutcome:
    async with SessionLocal() as session, session.begin():
        return await deliver_notification(session, notification_id)


async def _relay_outbox() -> int:
    async with SessionLocal() as session:
        ids = list(
            (
                await session.scalars(
                    select(OutboxEvent.id)
                    .where(OutboxEvent.published_at.is_(None))
                    .order_by(OutboxEvent.created_at)
                    .limit(200)
                )
            ).all()
        )
    for event_id in ids:
        await publish_outbox_event_best_effort(event_id)
    return len(ids)


@celery_app.task(
    name="queueless.expire_tickets",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=5,
)
def expire_tickets() -> int:
    return _run_async_task(_expire_tickets())


async def _expire_tickets() -> int:
    now = datetime.now(UTC)
    outbox_ids = []
    async with SessionLocal() as session, session.begin():
        tickets = list(
            (
                await session.scalars(
                    select(Ticket)
                    .where(
                        Ticket.status.in_([TicketStatus.WAITING, TicketStatus.SKIPPED]),
                        Ticket.expires_at.is_not(None),
                        Ticket.expires_at <= now,
                    )
                    .with_for_update(skip_locked=True)
                    .limit(200)
                )
            ).all()
        )
        for ticket in tickets:
            previous = ticket.status
            ticket.status = TicketStatus.EXPIRED
            ticket.version += 1
            event = await append_ticket_event(
                session,
                ticket=ticket,
                event_type="ticket.expired",
                from_status=previous,
                actor_user_id=None,
            )
            await enqueue_notification(
                session,
                channel="in_app",
                kind="ticket_expired",
                dedupe_key=f"ticket:{ticket.id}:{ticket.version}:expired:in_app",
                ticket_id=ticket.id,
                payload={
                    "title": "Vé đã hết hạn",
                    "message": f"Vé {ticket.display_number} đã hết thời gian chờ.",
                    "ticket_id": str(ticket.id),
                    "display_number": ticket.display_number,
                    "status": TicketStatus.EXPIRED.value,
                },
            )
            outbox_ids.append(event.id)
    for event_id in outbox_ids:
        await publish_outbox_event_best_effort(event_id)
    return len(outbox_ids)

