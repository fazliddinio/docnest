"""Shared async Redis connection pool."""

from __future__ import annotations

import redis.asyncio as redis

from app.core.config import settings

_pool: redis.ConnectionPool | None = None


def get_redis_pool() -> redis.ConnectionPool:
    """Return a process-wide Redis connection pool."""
    global _pool
    if _pool is None:
        _pool = redis.ConnectionPool.from_url(
            settings.redis_url,
            max_connections=settings.redis_max_connections,
            socket_connect_timeout=settings.redis_socket_connect_timeout,
            socket_timeout=settings.redis_socket_timeout,
            decode_responses=False,
        )
    return _pool


def get_redis_client() -> redis.Redis:
    """Create a Redis client backed by the shared pool."""
    return redis.Redis(connection_pool=get_redis_pool())


async def close_redis_pool() -> None:
    """Close the shared pool (app shutdown)."""
    global _pool
    if _pool is not None:
        await _pool.disconnect()
        _pool = None
