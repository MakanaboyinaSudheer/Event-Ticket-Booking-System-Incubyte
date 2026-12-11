"""Event rules (document 1, section 1.5).

Pure functions. The current time comes from an injected Clock (ADR-009).
"""

from datetime import datetime

from app.domain.clock import Clock
from app.domain.errors import EventHasBookingsError, EventStartedError
from app.domain.records import EventStatus

_ALLOWED_EVENT_TRANSITIONS = {
    EventStatus.DRAFT: frozenset({EventStatus.PUBLISHED, EventStatus.CANCELLED}),
    EventStatus.PUBLISHED: frozenset(
        {EventStatus.BOOKING_OPEN, EventStatus.BOOKING_CLOSED, EventStatus.CANCELLED}
    ),
    EventStatus.BOOKING_OPEN: frozenset(
        {EventStatus.BOOKING_CLOSED, EventStatus.CANCELLED, EventStatus.COMPLETED}
    ),
    EventStatus.BOOKING_CLOSED: frozenset(
        {EventStatus.BOOKING_OPEN, EventStatus.CANCELLED, EventStatus.COMPLETED}
    ),
    EventStatus.CANCELLED: frozenset(),
    EventStatus.COMPLETED: frozenset({EventStatus.ARCHIVED}),
    EventStatus.ARCHIVED: frozenset(),
}


def transition_event_status(
    current: EventStatus,
    target: EventStatus,
) -> EventStatus:
    """Return the target status or reject an unsafe lifecycle transition."""
    if target not in _ALLOWED_EVENT_TRANSITIONS[current]:
        raise ValueError(
            f"Event cannot transition from {current.value} to {target.value}.",
        )
    return target


def ensure_event_state_can_book(status: EventStatus) -> None:
    """Only published or explicitly booking-open events accept reservations."""
    if status not in {EventStatus.PUBLISHED, EventStatus.BOOKING_OPEN}:
        raise ValueError(f"Event status {status.value} does not allow booking.")


def _require_aware(value: datetime, name: str) -> None:
    """Reject naive datetimes so a time zone mistake cannot silently shift a rule."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware (UTC).")


def ensure_event_not_started(starts_at: datetime, clock: Clock) -> None:
    """An event is open only while its start time is strictly later than the current time.

    A start time equal to the current time counts as started (document 2, section 2.6).
    Used by booking (BR-03) and cancellation (BR-06).

    Raises:
        ValueError: starts_at or the clock's time is not timezone-aware.
        EventStartedError: the event start time is not later than now.
    """
    _require_aware(starts_at, "starts_at")
    now = clock.now()
    _require_aware(now, "clock time")

    if starts_at <= now:
        raise EventStartedError("This event has already started.")


def ensure_event_is_bookable(starts_at: datetime, clock: Clock) -> None:
    """BR-03: an event can be booked only before it starts."""
    ensure_event_not_started(starts_at, clock)


def ensure_event_can_be_deleted(confirmed_booking_count: int) -> None:
    """BR-11: an event with confirmed bookings cannot be deleted.

    The count is supplied by the service layer and includes confirmed bookings only.
    Cancelled bookings no longer hold seats and do not block deletion.

    Raises:
        ValueError: the count is negative (a programming error).
        EventHasBookingsError: at least one confirmed booking exists.
    """
    if confirmed_booking_count < 0:
        raise ValueError("Confirmed booking count must be non-negative.")
    if confirmed_booking_count > 0:
        raise EventHasBookingsError(confirmed_booking_count)
