"""Booking idempotency coordination across Redis cache and database fallback."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime

from redis import Redis
from redis.exceptions import RedisError

from app.domain.bookings import BookingRecord, BookingStatus
from app.domain.errors import IdempotencyConflictError
from app.repositories.booking_repository import BookingRepository

IDEMPOTENCY_TTL_SECONDS = 86_400

logger = logging.getLogger(__name__)


def request_fingerprint(event_id: int, tickets: int) -> str:
    """Compute a deterministic digest of the idempotent booking parameters."""
    raw = f"{event_id}:{tickets}".encode()
    return hashlib.sha256(raw).hexdigest()


def serialize_booking(booking: BookingRecord, request_hash: str) -> str:
    """Serialize a booking record and request fingerprint for Redis caching."""
    payload = {
        "request_hash": request_hash,
        "booking": {
            "id": booking.id,
            "user_id": booking.user_id,
            "event_id": booking.event_id,
            "tickets": booking.tickets,
            "unit_price_cents": booking.unit_price_cents,
            "total_cents": booking.total_cents,
            "status": booking.status.value,
            "booked_at": booking.booked_at.isoformat(),
            "cancelled_at": booking.cancelled_at.isoformat() if booking.cancelled_at else None,
        },
    }
    return json.dumps(payload)


def deserialize_booking(raw: str) -> tuple[str, BookingRecord]:
    """Reconstruct a cached booking record and its request fingerprint."""
    data = json.loads(raw)
    booking_data = data["booking"]
    record = BookingRecord(
        id=int(booking_data["id"]),
        user_id=int(booking_data["user_id"]),
        event_id=int(booking_data["event_id"]),
        tickets=int(booking_data["tickets"]),
        unit_price_cents=int(booking_data["unit_price_cents"]),
        total_cents=int(booking_data["total_cents"]),
        status=BookingStatus(booking_data["status"]),
        booked_at=datetime.fromisoformat(booking_data["booked_at"]),
        cancelled_at=(
            datetime.fromisoformat(booking_data["cancelled_at"])
            if booking_data["cancelled_at"]
            else None
        ),
    )
    return str(data["request_hash"]), record


class IdempotencyCoordinator:
    """Coordinates Redis read-through caching and DB fallback for Idempotency-Key."""

    def __init__(
        self,
        *,
        booking_repo: BookingRepository,
        redis_client: Redis | None = None,
    ) -> None:
        self._booking_repo = booking_repo
        self._redis = redis_client

    def _cache_key(self, user_id: int, idempotency_key: str) -> str:
        return f"idempotency:book:{user_id}:{idempotency_key}"

    def _lookup_and_verify_db_booking(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: int,
        idempotency_key: str,
    ) -> BookingRecord | None:
        existing = self._booking_repo.get_by_idempotency_key(
            user_id=user_id,
            idempotency_key=idempotency_key,
        )
        if existing is None:
            return None
        if existing.event_id != event_id or existing.tickets != tickets:
            raise IdempotencyConflictError(
                "Idempotency-Key was already used with different request parameters."
            )
        return existing

    def check(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: int,
        idempotency_key: str,
    ) -> BookingRecord | None:
        """Return a matching prior booking or raise IdempotencyConflictError on mismatch."""
        req_hash = request_fingerprint(event_id, tickets)
        redis_key = self._cache_key(user_id, idempotency_key)

        if self._redis is not None:
            try:
                cached = self._redis.get(redis_key)
                if cached is not None:
                    stored_hash, stored_booking = deserialize_booking(str(cached))
                    if stored_hash != req_hash:
                        raise IdempotencyConflictError(
                            "Idempotency-Key was already used with different request parameters."
                        )
                    return stored_booking
            except RedisError as exc:
                logger.warning(
                    "Idempotency cache read failed; falling back to database: %s",
                    type(exc).__name__,
                )

        return self._lookup_and_verify_db_booking(
            user_id=user_id,
            event_id=event_id,
            tickets=tickets,
            idempotency_key=idempotency_key,
        )

    def store(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: int,
        idempotency_key: str,
        booking: BookingRecord,
    ) -> None:
        """Cache a newly committed booking in Redis on a best-effort basis."""
        if self._redis is None:
            return
        req_hash = request_fingerprint(event_id, tickets)
        redis_key = self._cache_key(user_id, idempotency_key)
        try:
            self._redis.setex(
                redis_key,
                IDEMPOTENCY_TTL_SECONDS,
                serialize_booking(booking, req_hash),
            )
        except RedisError as exc:
            logger.warning(
                "Idempotency cache write failed; database record preserved: %s",
                type(exc).__name__,
            )

    def resolve_unique_violation(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: int,
        idempotency_key: str,
    ) -> BookingRecord | None:
        """Resolve an IntegrityError caused by a concurrent request using the same key."""
        return self._lookup_and_verify_db_booking(
            user_id=user_id,
            event_id=event_id,
            tickets=tickets,
            idempotency_key=idempotency_key,
        )
