from __future__ import annotations

import asyncio
import uuid
from contextlib import suppress

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from redis.exceptions import RedisError
from sqlalchemy import select

from app.api.deps import principal_from_token
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import DomainError
from app.core.redis import get_redis
from app.core.security import decode_public_ws_ticket
from app.models.operations import OutboxEvent
from app.services.public_queue import PublicQueueService

router = APIRouter(tags=["Realtime"])


def _parse_channel(channel: str) -> tuple[str, uuid.UUID]:
    parts = channel.split(":")
    if len(parts) != 3 or parts[1] != "branch" or parts[0] not in {"public", "staff"}:
        raise DomainError("INVALID_WS_CHANNEL", "Kênh thời gian thực không hợp lệ", 400)
    try:
        return parts[0], uuid.UUID(parts[2])
    except ValueError as exc:
        raise DomainError("INVALID_WS_CHANNEL", "Mã chi nhánh không hợp lệ", 400) from exc


def _envelope(event: OutboxEvent) -> dict:
    return {
        "id": str(event.id),
        "type": event.event_type,
        "version": event.stream_version,
        "occurred_at": event.created_at.isoformat(),
        "payload": event.payload,
    }


async def _authenticate(channel_type: str, branch_id: uuid.UUID, ticket: str) -> None:
    if channel_type == "public":
        decode_public_ws_ticket(ticket, branch_id)
        return
    async with SessionLocal() as session:
        principal = await principal_from_token(session, ticket)
        principal.require_branch(branch_id)


async def _events_after(branch_id: uuid.UUID, version: int, limit: int = 500) -> list[dict]:
    async with SessionLocal() as session:
        events = list(
            (
                await session.scalars(
                    select(OutboxEvent)
                    .where(
                        OutboxEvent.branch_id == branch_id,
                        OutboxEvent.stream_version > version,
                    )
                    .order_by(OutboxEvent.stream_version)
                    .limit(limit)
                )
            ).all()
        )
        return [_envelope(event) for event in events]


@router.websocket("/ws/{channel}")
async def branch_events(websocket: WebSocket, channel: str) -> None:
    origin = websocket.headers.get("origin")
    if origin is None or origin not in get_settings().cors_origins:
        await websocket.close(code=4403, reason="Origin không được phép")
        return
    await websocket.accept()
    pubsub = None
    try:
        channel_type, branch_id = _parse_channel(channel)
        auth_frame = await asyncio.wait_for(websocket.receive_json(), timeout=5)
        if (
            not isinstance(auth_frame, dict)
            or auth_frame.get("type") != "authenticate"
            or not isinstance(auth_frame.get("ticket"), str)
        ):
            raise DomainError("WS_AUTH_REQUIRED", "Cần xác thực kết nối", 401)
        await _authenticate(channel_type, branch_id, auth_frame["ticket"])
        since = max(0, int(websocket.query_params.get("since", "0")))

        # Redis wakes the reader. PostgreSQL supplies the events in stream order.
        redis = get_redis()
        if redis is not None:
            pubsub = redis.pubsub()
            try:
                await pubsub.subscribe(f"queueless:branch:{branch_id}")
            except (RedisError, OSError):
                with suppress(Exception):
                    await pubsub.aclose()
                pubsub = None

        async with SessionLocal() as session:
            snapshot = await PublicQueueService(session).snapshot(branch_id)
        await websocket.send_json(jsonable_encoder({"type": "authenticated", "snapshot": snapshot}))
        last_version = int(snapshot["version"])
        if since > last_version or (since > 0 and last_version - since >= 500):
            await websocket.send_json(
                jsonable_encoder({"type": "resync_required", "snapshot": snapshot})
            )
        elif since > 0:
            last_version = since
        loop = asyncio.get_running_loop()
        last_heartbeat = loop.time()
        next_poll = 0.0
        while True:
            notified = False
            if pubsub is not None:
                try:
                    message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    notified = message is not None
                except (RedisError, OSError):
                    with suppress(Exception):
                        await pubsub.aclose()
                    pubsub = None
            else:
                await asyncio.sleep(1)

            if notified or loop.time() >= next_poll:
                events = await _events_after(branch_id, last_version)
                next_poll = loop.time() + 3
                for event in events:
                    await websocket.send_json(event)
                    last_version = int(event["version"])
                if len(events) == 500:
                    next_poll = 0

            if loop.time() - last_heartbeat >= 20:
                await websocket.send_json({"type": "ping"})
                last_heartbeat = loop.time()

            try:
                frame = await asyncio.wait_for(websocket.receive_json(), timeout=0.01)
                if isinstance(frame, dict) and frame.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
            except TimeoutError:
                pass
    except WebSocketDisconnect:
        pass
    except (DomainError, ValueError, TypeError, TimeoutError) as exc:
        code = exc.code if isinstance(exc, DomainError) else "INVALID_WS_FRAME"
        with suppress(RuntimeError):
            await websocket.send_json({"type": "error", "code": code})
        with suppress(RuntimeError):
            await websocket.close(code=4401 if isinstance(exc, DomainError) and exc.status_code == 401 else 4400)
    finally:
        if pubsub is not None:
            with suppress(Exception):
                await pubsub.aclose()

