"""BR-11: an event with bookings cannot be deleted (document 1, section 1.5; TC-E14, TC-E15).

The rule counts confirmed bookings only. A cancelled booking no longer holds seats, so it
does not block deletion. The service layer supplies the count from the repository.
"""

import pytest

from app.domain.errors import EventHasBookingsError
from app.domain.events import ensure_event_can_be_deleted


def test_event_without_bookings_can_be_deleted() -> None:
    ensure_event_can_be_deleted(confirmed_booking_count=0)


@pytest.mark.parametrize("count", [1, 3, 250])
def test_event_with_confirmed_bookings_cannot_be_deleted(count: int) -> None:
    with pytest.raises(EventHasBookingsError) as error:
        ensure_event_can_be_deleted(confirmed_booking_count=count)

    assert error.value.confirmed_booking_count == count


def test_negative_booking_count_is_a_programming_error() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        ensure_event_can_be_deleted(confirmed_booking_count=-1)
