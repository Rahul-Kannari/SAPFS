"""
Fail-open Redis JSON cache with strict role/student key isolation and explicit write invalidation.
"""
import json
import logging
from typing import Any, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

_redis_client = None


def _get_redis():
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    try:
        import redis.asyncio as aioredis
        _redis_client = aioredis.from_url(
            settings.REDIS_URL,
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=0.75,
            socket_timeout=0.75,
        )
        return _redis_client
    except Exception as exc:
        logger.debug(f"[Cache] Redis client init skipped: {exc}")
        return None


def reset_cache_client() -> None:
    global _redis_client
    _redis_client = None


def build_scoped_cache_key(namespace: str, current_user: Any) -> str:
    """Guarantee student-scoped cache isolation: students never read institution or peer keys."""
    role_val = getattr(getattr(current_user, "role", None), "value", str(getattr(current_user, "role", "unknown"))).lower()
    if role_val == "student":
        return f"sapfs:{namespace}:stu:{getattr(current_user, 'id', 'anon')}"
    return f"sapfs:{namespace}:inst"


async def cache_get_json(key: str) -> Optional[Any]:
    client = _get_redis()
    if client is None:
        return None
    try:
        raw = await client.get(key)
        return json.loads(raw) if raw is not None else None
    except Exception as exc:
        logger.debug(f"[Cache] Fail-open get error for {key}: {exc}")
        return None


async def cache_set_json(key: str, value: Any, ttl_seconds: int = 60) -> None:
    client = _get_redis()
    if client is None:
        return
    try:
        await client.set(key, json.dumps(value, default=str), ex=ttl_seconds)
    except Exception as exc:
        logger.debug(f"[Cache] Fail-open set error for {key}: {exc}")


async def invalidate_dashboard_cache(user_id: Optional[str] = None) -> None:
    """Invalidate institution dashboard caches (and optionally a student's cache) after DB writes."""
    client = _get_redis()
    if client is None:
        return
    namespaces = ("dash_stats", "perf_trends", "risk_heatmap", "att_analytics", "analytics_summary")
    keys = [f"sapfs:{ns}:inst" for ns in namespaces]
    if user_id:
        keys.extend(f"sapfs:{ns}:stu:{user_id}" for ns in namespaces)
    try:
        if keys:
            await client.delete(*keys)
    except Exception as exc:
        logger.debug(f"[Cache] Fail-open invalidation error: {exc}")
