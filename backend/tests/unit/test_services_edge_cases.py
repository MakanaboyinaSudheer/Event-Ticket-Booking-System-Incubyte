"""Service-layer unit tests with fakes covering edge cases and 95%+ coverage target."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError

from app.domain.bookings import BookingRecord, BookingStatus
from app.domain.errors import (
    EventHasBookingsError,
    IdempotencyConflictError,
    NotFoundError,
    SeatInvariantError,
    SeatsInsufficientError,
    ValidationError,
)
from app.domain.records import EventCategory, EventRecord, EventStatus
from app.services.booking_service import BookingService
from app.services.event_service import EventService
from tests.support.fixed_clock import FixedClock


def _sample_event(now: datetime, *, seats_available: int = 5) -> EventRecord:
    return EventRecord(
        id=10,
        event_code="EVT-10",
        name="Sample",
        venue="Hall",
        category=EventCategory.CONCERT,
        starts_at=now + timedelta(days=2),
        price_cents=2500,
        total_seats=10,
        seats_available=seats_available,
        status=EventStatus.PUBLISHED,
        created_at=now,
        updated_at=now,
    )


def _sample_booking(now: datetime, *, event_id: int = 10, tickets: int = 2) -> BookingRecord:
    return BookingRecord(
        id=99,
        user_id=1,
        event_id=event_id,
        tickets=tickets,
        unit_price_cents=2500,
        total_cents=2500 * tickets,
        status=BookingStatus.CONFIRMED,
        booked_at=now,
        cancelled_at=None,
    )


def test_event_service_validates_price_range_and_handles_integrity_error_on_delete() -> None:
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)
    event_repo = MagicMock()
    session = MagicMock()
    service = EventService(event_repo=event_repo, session=session, clock=clock)

    with pytest.raises(ValidationError):
        service.search_events(min_price_cents=5000, max_price_cents=1000)

    event_repo.get_by_id.return_value = _sample_event(now)
    event_repo.count_confirmed_bookings.return_value = 0
    event_repo.delete.side_effect = IntegrityError("DELETE", {}, Exception("FK"))
    with pytest.raises(EventHasBookingsError):
        service.delete_event(10)
    session.rollback.assert_called_once()


def test_booking_service_handles_missing_event_long_key_and_race_loss() -> None:
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)
    event_repo = MagicMock()
    booking_repo = MagicMock()
    session = MagicMock()
    service = BookingService(
        event_repo=event_repo,
        booking_repo=booking_repo,
        session=session,
        clock=clock,
        redis_client=None,
    )

    with pytest.raises(ValidationError):
        service.book_tickets(user_id=1, event_id=10, tickets=1, idempotency_key="x" * 65)

    event_repo.get_by_id.return_value = None
    with pytest.raises(NotFoundError):
        service.book_tickets(user_id=1, event_id=999, tickets=1)

    with pytest.raises(NotFoundError):
        service.add_seats(event_id=999, seats=5)

    # Atomic reserve fails due to concurrent taker -> rolls back and raises SeatsInsufficientError
    event_repo.get_by_id.side_effect = [
        _sample_event(now, seats_available=2),
        _sample_event(now, seats_available=0),
    ]
    booking_repo.get_by_idempotency_key.return_value = None
    event_repo.reserve_seats_atomic.return_value = False
    with pytest.raises(SeatsInsufficientError) as exc_info:
        service.book_tickets(user_id=1, event_id=10, tickets=2)
    assert exc_info.value.available == 0
    session.rollback.assert_called()


def test_booking_service_falls_back_to_db_when_redis_errors_and_handles_race_insert() -> None:
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)
    event_repo = MagicMock()
    booking_repo = MagicMock()
    session = MagicMock()
    redis_client = MagicMock()
    redis_client.get.side_effect = RedisError("redis down")
    redis_client.setex.side_effect = RedisError("redis down")

    service = BookingService(
        event_repo=event_repo,
        booking_repo=booking_repo,
        session=session,
        clock=clock,
        redis_client=redis_client,
    )

    # DB idempotency hit with matching params
    existing = _sample_booking(now, event_id=10, tickets=2)
    booking_repo.get_by_idempotency_key.return_value = existing
    replayed = service.book_tickets(user_id=1, event_id=10, tickets=2, idempotency_key="k1")
    assert replayed.id == existing.id

    # DB idempotency hit with conflicting params
    with pytest.raises(IdempotencyConflictError):
        service.book_tickets(user_id=1, event_id=10, tickets=3, idempotency_key="k1")

    # Race during insert (IntegrityError on idempotency_key) replays existing record
    booking_repo.get_by_idempotency_key.side_effect = [None, existing]
    event_repo.get_by_id.return_value = _sample_event(now, seats_available=5)
    event_repo.reserve_seats_atomic.return_value = True
    booking_repo.create.side_effect = IntegrityError("INSERT", {}, Exception("dup key"))
    recovered = service.book_tickets(user_id=1, event_id=10, tickets=2, idempotency_key="k2")
    assert recovered.id == existing.id


def test_booking_service_cancel_guards_missing_records_and_seat_invariant() -> None:
    now = datetime(2026, 12, 10, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)
    event_repo = MagicMock()
    booking_repo = MagicMock()
    session = MagicMock()
    service = BookingService(
        event_repo=event_repo,
        booking_repo=booking_repo,
        session=session,
        clock=clock,
    )

    booking_repo.get_by_id_for_update.return_value = None
    with pytest.raises(NotFoundError):
        service.cancel_user_booking(booking_id=404, requester_id=1)

    booking_repo.get_by_id_for_update.return_value = _sample_booking(now)
    event_repo.get_by_id.return_value = None
    with pytest.raises(NotFoundError):
        service.cancel_user_booking(booking_id=99, requester_id=1)

    event_repo.get_by_id.return_value = _sample_event(now)
    booking_repo.mark_cancelled.return_value = _sample_booking(now)
    event_repo.release_seats_atomic.return_value = False
    with pytest.raises(SeatInvariantError):
        service.cancel_user_booking(booking_id=99, requester_id=1)
