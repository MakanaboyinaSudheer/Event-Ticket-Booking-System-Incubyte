"""Event rules (document 1, section 1.5).

Pure functions. The current time comes from an injected Clock (ADR-009).
"""

from datetime import datetime

from app.domain.clock import Clock
from app.domain.errors import EventStartedError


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
