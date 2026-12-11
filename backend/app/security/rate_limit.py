"""Redis-backed fixed-window rate limiter with explicit failure policy (NFR-03, TC-N03)."""

from __future__ import annotations

import logging
import time

from redis import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.domain.errors import RateLimitedError, RateLimiterUnavailableError

logger = logging.getLogger(__name__)


def enforce_rate_limit(
    *,
    redis_client: Redis | None,
    key_prefix: str,
    client_ip: str,
    limit_per_minute: int,
    fail_closed: bool = False,
) -> None:
    """Increment the per-minute request counter in Redis and enforce limits."""
    if limit_per_minute <= 0:
        return

    if redis_client is None:
        if fail_closed:
            logger.error(
                "Auth rate limiter Redis client missing under fail-closed policy (prefix=%s).",
                key_prefix,
            )
            raise RateLimiterUnavailableError(
                "Authentication service temporarily unavailable. Please try again shortly."
            )
        logger.warning(
            "Auth rate limiter Redis client missing; allowing request under fail-open policy."
        )
        return

    minute_bucket = int(time.time() // 60)
    redis_key = f"ratelimit:{key_prefix}:{client_ip}:{minute_bucket}"
    try:
        current = int(redis_client.incr(redis_key))
        if current == 1:
            redis_client.expire(redis_key, 65)
    except (RedisConnectionError, RedisTimeoutError) as exc:
        _handle_redis_failure(exc, key_prefix=key_prefix, fail_closed=fail_closed)
        return
    except RedisError as exc:
        _handle_redis_failure(exc, key_prefix=key_prefix, fail_closed=fail_closed)
        return

    if current > limit_per_minute:
        raise RateLimitedError("Too many authentication attempts. Please try again shortly.")


def _handle_redis_failure(exc: RedisError, *, key_prefix: str, fail_closed: bool) -> None:
    error_kind = type(exc).__name__
    if fail_closed:
        logger.error(
            "Rate limiter Redis outage (%s) for prefix=%s; failing closed (503).",
            error_kind,
            key_prefix,
        )
        raise RateLimiterUnavailableError(
            "Authentication service temporarily unavailable. Please try again shortly."
        ) from exc

    logger.warning(
        "Rate limiter Redis outage (%s) for prefix=%s; allowing request under fail-open policy.",
        error_kind,
        key_prefix,
    )
