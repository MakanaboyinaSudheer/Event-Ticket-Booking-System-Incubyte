"""BR-03: events whose start time has passed cannot be booked.

Document 1, section 1.5; document 2, section 2.6 (booking flow step 5);
test cases TC-B06 and TC-B07.

Boundary decision: an event whose start time equals the current time has started,
so it cannot be booked. Only a start time strictly later than now is bookable.
"""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.errors import EventStartedError
from app.domain.events import ensure_event_is_bookable
from tests.support.fixed_clock import FixedClock

NOW = datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC)


def test_rejects_event_that_started_in_the_past() -> None:
    clock = FixedClock(NOW)

    with pytest.raises(EventStartedError):
        ensure_event_is_bookable(starts_at=NOW - timedelta(hours=1), clock=clock)


def test_rejects_event_whose_start_equals_current_time() -> None:
    clock = FixedClock(NOW)

    with pytest.raises(EventStartedError):
        ensure_event_is_bookable(starts_at=NOW, clock=clock)


def test_accepts_event_starting_one_second_in_the_future() -> None:
    clock = FixedClock(NOW)

    ensure_event_is_bookable(starts_at=NOW + timedelta(seconds=1), clock=clock)


def test_decision_uses_the_injected_clock_not_the_system_time() -> None:
    # The event is dated in 2026, but the injected clock is set past it.
    event_start = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)
    clock = FixedClock(datetime(2026, 12, 10, 12, 30, 0, tzinfo=UTC))

    with pytest.raises(EventStartedError):
        ensure_event_is_bookable(starts_at=event_start, clock=clock)


def test_clock_advance_moves_the_boundary() -> None:
    start = NOW + timedelta(minutes=5)
    clock = FixedClock(NOW)
    ensure_event_is_bookable(starts_at=start, clock=clock)

    clock.advance(seconds=5 * 60)

    with pytest.raises(EventStartedError):
        ensure_event_is_bookable(starts_at=start, clock=clock)


def test_rejects_naive_datetimes_to_avoid_time_zone_ambiguity() -> None:
    clock = FixedClock(NOW)
    naive_start = datetime(2026, 12, 10, 12, 0, 0)  # no tzinfo

    with pytest.raises(ValueError, match="timezone-aware"):
        ensure_event_is_bookable(starts_at=naive_start, clock=clock)
