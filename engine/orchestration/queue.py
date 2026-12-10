from __future__ import annotations

import logging

from engine.config import get_settings

logger = logging.getLogger(__name__)

JOB_CHANNEL = "vikara:jobs:ready"

_redis_client = None


def _client():
    global _redis_client
    if _redis_client is not None:
        return _redis_client
    settings = get_settings()
    if not settings.redis_url:
        return None
    try:
        import redis

        _redis_client = redis.Redis.from_url(
            settings.redis_url, socket_connect_timeout=1, socket_timeout=1
        )
        _redis_client.ping()
    except Exception as exc:
        logger.debug(
            "Redis unavailable; relying on database polling",
            extra={"extra": {"error": str(exc)}},
        )
        _redis_client = None
    return _redis_client


def notify_job_ready() -> None:
    """Best-effort wakeup for idle workers. Database polling remains the fallback."""
    try:
        client = _client()
        if client is not None:
            client.publish(JOB_CHANNEL, "job_ready")
    except Exception as exc:
        logger.debug("Redis notify failed", extra={"extra": {"error": str(exc)}})
