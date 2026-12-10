"""Edge cases not covered by rule tests: the production clock and invalid capacity input.

These tests describe behaviour that was already implemented when they were written, so
they pass on the first run. They close coverage gaps reported for the domain layer.
"""

from datetime import UTC, datetime

import pytest

from app.domain.clock import SystemClock
from app.domain.errors import InvalidSeatCountError
from app.domain.seats import SeatInventory


def test_system_clock_returns_a_timezone_aware_utc_time() -> None:
    before = datetime.now(UTC)

    current = SystemClock().now()

    after = datetime.now(UTC)
    assert current.tzinfo is not None
    assert current.utcoffset() == UTC.utcoffset(current)
    assert before <= current <= after


@pytest.mark.parametrize("new_total", [-1, 1.5, True, "10"])
def test_change_total_rejects_values_that_are_not_whole_non_negative_counts(
    new_total: object,
) -> None:
    inventory = SeatInventory(total_seats=10, seats_available=10)

    with pytest.raises(InvalidSeatCountError):
        inventory.change_total(new_total)  # type: ignore[arg-type]
