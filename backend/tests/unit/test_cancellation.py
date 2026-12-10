"""BR-05, BR-06, BR-07, BR-08: booking cancellation rules.

Document 1, section 1.5; document 2, section 2.6 (cancellation flow);
test cases TC-B15, TC-B16, TC-B17, TC-B18.

Check order (decision): ownership first, so a non-owner learns nothing about the
booking; then already-cancelled; then event start time.

The cancellation function is pure. It returns a new record rather than changing the
existing one, so a rejected cancellation cannot leave partial state behind.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.bookings import BookingRecord, BookingStatus, cancel_booking
from app.domain.errors import AlreadyCancelledError, EventStartedError, ForbiddenError
from tests.support.fixed_clock import FixedClock

NOW = datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC)
OWNER_ID = 1
OTHER_USER_ID = 2
EVENT_START = NOW + timedelta(days=3)


def make_booking(
    tickets: int = 2,
    status: BookingStatus = BookingStatus.CONFIRMED,
    user_id: int = OWNER_ID,
) -> BookingRecord:
    return BookingRecord(
        id=100,
        user_id=user_id,
        event_id=42,
        tickets=tickets,
        unit_price_cents=4500,
        total_cents=4500 * tickets,
        status=status,
        booked_at=NOW - timedelta(days=1),
        cancelled_at=None,
    )


def test_owner_cancels_confirmed_future_booking() -> None:
    booking = make_booking(tickets=2)
    clock = FixedClock(NOW)

    result = cancel_booking(
        booking, requester_id=OWNER_ID, event_starts_at=EVENT_START, clock=clock
    )

    assert result.booking.status is BookingStatus.CANCELLED
    assert result.booking.cancelled_at == NOW


def test_cancellation_returns_the_booked_tickets_to_seats_available() -> None:
    booking = make_booking(tickets=3)

    result = cancel_booking(
        booking, requester_id=OWNER_ID, event_starts_at=EVENT_START, clock=FixedClock(NOW)
    )

    assert result.seats_returned == 3


def test_non_owner_cannot_cancel_and_nothing_changes() -> None:
    booking = make_booking(tickets=2)

    with pytest.raises(ForbiddenError):
        cancel_booking(
            booking,
            requester_id=OTHER_USER_ID,
            event_starts_at=EVENT_START,
            clock=FixedClock(NOW),
        )

    assert booking.status is BookingStatus.CONFIRMED
    assert booking.cancelled_at is None


def test_cancellation_is_allowed_one_second_before_the_event_starts() -> None:
    booking = make_booking()
    clock = FixedClock(EVENT_START - timedelta(seconds=1))

    result = cancel_booking(
        booking, requester_id=OWNER_ID, event_starts_at=EVENT_START, clock=clock
    )

    assert result.booking.status is BookingStatus.CANCELLED


def test_cancellation_is_rejected_when_the_event_has_started() -> None:
    booking = make_booking()
    clock = FixedClock(EVENT_START)  # boundary: start equals now counts as started

    with pytest.raises(EventStartedError):
        cancel_booking(
            booking, requester_id=OWNER_ID, event_starts_at=EVENT_START, clock=clock
        )

    assert booking.status is BookingStatus.CONFIRMED


def test_second_cancellation_is_rejected() -> None:
    booking = make_booking()
    first = cancel_booking(
        booking, requester_id=OWNER_ID, event_starts_at=EVENT_START, clock=FixedClock(NOW)
    )

    with pytest.raises(AlreadyCancelledError):
        cancel_booking(
            first.booking,
            requester_id=OWNER_ID,
            event_starts_at=EVENT_START,
            clock=FixedClock(NOW),
        )


def test_already_cancelled_error_takes_precedence_over_started_event() -> None:
    cancelled = make_booking(status=BookingStatus.CANCELLED)

    with pytest.raises(AlreadyCancelledError):
        cancel_booking(
            cancelled,
            requester_id=OWNER_ID,
            event_starts_at=EVENT_START,
            clock=FixedClock(EVENT_START + timedelta(hours=1)),
        )


def test_rejected_cancellation_does_not_modify_the_original_record() -> None:
    booking = make_booking(tickets=2)

    with pytest.raises(EventStartedError):
        cancel_booking(
            booking,
            requester_id=OWNER_ID,
            event_starts_at=EVENT_START,
            clock=FixedClock(EVENT_START),
        )

    assert booking == make_booking(tickets=2)
