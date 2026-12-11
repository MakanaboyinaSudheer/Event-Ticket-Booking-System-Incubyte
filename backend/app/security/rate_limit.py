"""Redis-backed sliding/fixed window rate limiter for auth endpoints (NFR-03, TC-N03)."""

from __future__ import annotations

import time

from redis import Redis
from redis.exceptions import RedisError

from app.domain.errors import RateLimitedError


def enforce_rate_limit(
    *,
    redis_client: Redis | None,
    key_prefix: str,
    client_ip: str,
    limit_per_minute: int,
) -> None:
    """Increment the per-minute request counter in Redis and reject when exceeded."""
    if redis_client is None or limit_per_minute <= 0:
        return

    minute_bucket = int(time.time() // 60)
    redis_key = f"ratelimit:{key_prefix}:{client_ip}:{minute_bucket}"
    try:
        current = int(redis_client.incr(redis_key))
        if current == 1:
            redis_client.expire(redis_key, 65)
    except RedisError:
        # Fail open if Redis is temporarily unreachable (documented in section 5.9 L-07).
        return

    if current > limit_per_minute:
        raise RateLimitedError("Too many authentication attempts. Please try again shortly.")
