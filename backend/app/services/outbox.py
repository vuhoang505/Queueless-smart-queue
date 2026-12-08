from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import SessionLocal
from app.core.redis import get_redis
from app.models.operations import BranchStreamPosition, OutboxEvent


async def append_outbox_event(
    session: AsyncSession,
    *,
    aggregate_type: str,
    aggregate_id: uuid.UUID,
    branch_id: uuid.UUID | None,
    event_type: str,
    event_version: int,
    payload: dict[str, Any],
) -> OutboxEvent:
    stream_version: int | None = None
    if branch_id is not None:
        await session.execute(
            pg_insert(BranchStreamPosition)
            .values(branch_id=branch_id, last_version=0)
            .on_conflict_do_nothing(index_elements=[BranchStreamPosition.branch_id])
        )
        position = await session.scalar(
            select(BranchStreamPosition)
            .where(BranchStreamPosition.branch_id == branch_id)
            .with_for_update()
        )
        assert position is not None
        position.last_version += 1
        stream_version = position.last_version

    event = OutboxEvent(
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        branch_id=branch_id,
        event_type=event_type,
        event_version=event_version,
        stream_version=stream_version,
        payload=payload,
        created_at=datetime.now(UTC),
    )
    session.add(event)
    await session.flush()
    return event


async def publish_outbox_event_best_effort(event_id: uuid.UUID) -> None:
    """Publish only after commit. Failed publications remain available to the Celery relay."""
    redis = get_redis()
    if redis is None:
        return
    async with SessionLocal() as session:
        event = await session.get(OutboxEvent, event_id)
        if event is None or event.published_at is not None:
            return
        envelope = {
            "id": str(event.id),
            "type": event.event_type,
            "branch_id": str(event.branch_id) if event.branch_id else None,
            "version": event.stream_version,
            "aggregate_version": event.event_version,
            "occurred_at": event.created_at.isoformat(),
            "payload": event.payload,
        }
        channel = f"queueless:branch:{event.branch_id}" if event.branch_id else "queueless:system"
        try:
            import orjson

            await redis.publish(channel, orjson.dumps(envelope))
            event.published_at = datetime.now(UTC)
            event.attempts += 1
            await session.commit()
        except Exception as exc:
            await session.rollback()
            async with session.begin():
                failed = await session.get(OutboxEvent, event_id, with_for_update=True)
                if failed is not None:
                    failed.attempts += 1
                    failed.last_error = str(exc)[:2000]

