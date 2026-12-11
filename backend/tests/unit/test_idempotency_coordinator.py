"""Unit tests for IdempotencyCoordinator cache hits, mismatches, and DB fallbacks."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from redis.exceptions import RedisError

from app.domain.bookings import BookingRecord, BookingStatus
from app.domain.errors import IdempotencyConflictError
from app.services.idempotency import (
    IdempotencyCoordinator,
    request_fingerprint,
    serialize_booking,
)


def _sample_booking() -> BookingRecord:
    return BookingRecord(
        id=42,
        user_id=7,
        event_id=10,
        tickets=2,
        unit_price_cents=1500,
        total_cents=3000,
        status=BookingStatus.CONFIRMED,
        booked_at=datetime(2026, 12, 10, 12, 0, tzinfo=UTC),
        cancelled_at=None,
    )


def test_idempotency_coordinator_redis_hit_and_conflict() -> None:
    booking = _sample_booking()
    booking_repo = MagicMock()
    redis_client = MagicMock()
    payload = serialize_booking(booking, request_fingerprint(10, 2))
    redis_client.get.return_value = payload

    coordinator = IdempotencyCoordinator(booking_repo=booking_repo, redis_client=redis_client)
    replayed = coordinator.check(user_id=7, event_id=10, tickets=2, idempotency_key="abc")
    assert replayed == booking
    booking_repo.get_by_idempotency_key.assert_not_called()

    with pytest.raises(IdempotencyConflictError):
        coordinator.check(user_id=7, event_id=10, tickets=3, idempotency_key="abc")


def test_idempotency_coordinator_logs_warning_and_falls_back_on_redis_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    booking = _sample_booking()
    booking_repo = MagicMock()
    booking_repo.get_by_idempotency_key.return_value = None
    redis_client = MagicMock()
    redis_client.get.side_effect = RedisError("timeout")
    redis_client.setex.side_effect = RedisError("timeout")

    coordinator = IdempotencyCoordinator(booking_repo=booking_repo, redis_client=redis_client)
    with caplog.at_level("WARNING"):
        assert coordinator.check(user_id=7, event_id=10, tickets=2, idempotency_key="abc") is None
        coordinator.store(
            user_id=7,
            event_id=10,
            tickets=2,
            idempotency_key="abc",
            booking=booking,
        )

    assert "falling back to database" in caplog.text
    assert "database record preserved" in caplog.text
