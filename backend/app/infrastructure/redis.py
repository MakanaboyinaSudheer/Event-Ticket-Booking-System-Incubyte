"""Redis client factory for rate limiting and idempotency keys (ADR-005)."""

from __future__ import annotations

from redis import Redis


def create_redis_client(redis_url: str) -> Redis:
    """Create a Redis client from a connection URL."""
    return Redis.from_url(redis_url, decode_responses=True)
