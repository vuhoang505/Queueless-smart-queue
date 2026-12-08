from __future__ import annotations

from fastapi import Request

from app.core.config import get_settings
from app.core.errors import DomainError
from app.core.redis import get_redis


async def rate_limit(request: Request) -> None:
    """Redis fixed-window limiter; fail open so Redis outages do not stop core queue operations."""
    redis = get_redis()
    if redis is None:
        return
    address = request.client.host if request.client else "unknown"
    route = request.scope.get("route")
    route_key = getattr(route, "path", request.url.path)
    key = f"ratelimit:{route_key}:{address}"
    try:
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, 60)
        if count > get_settings().rate_limit_per_minute:
            raise DomainError("RATE_LIMITED", "Bạn thao tác quá nhanh, vui lòng thử lại", 429)
    except DomainError:
        raise
    except Exception:
        return

