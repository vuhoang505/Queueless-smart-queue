from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionLocal
from app.core.redis import get_redis

router = APIRouter(tags=["Sức khỏe hệ thống"])


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready() -> JSONResponse:
    components: dict[str, str] = {}
    try:
        async with SessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError, TimeoutError):
        return JSONResponse(
            status_code=503,
            content={"status": "not_ready", "components": {"postgresql": "unavailable"}},
        )
    components["postgresql"] = "ok"
    redis = get_redis()
    if redis is None:
        components["redis"] = "not_configured"
    else:
        try:
            await redis.ping()
            components["redis"] = "ok"
        except Exception:
            # PostgreSQL remains the source of truth; Redis failure degrades realtime only.
            components["redis"] = "degraded"
    return JSONResponse({"status": "ready", "components": components})

