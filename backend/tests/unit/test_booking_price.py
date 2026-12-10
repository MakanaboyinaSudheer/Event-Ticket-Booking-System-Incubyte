"""BR-04: price snapshot and booking total (document 1, section 1.5; TC-B05, TC-B22).

Money is stored as integer cents (ADR-003). The booking copies the unit price at the
time it is made, and the total is unit price multiplied by ticket count.

Note: the database-level guarantee that a later event price change does not alter an
existing booking is verified in the integration tests (phase P2, TC-B22). The tests
here cover the domain calculation and value semantics of the snapshot.
"""

import dataclasses

import pytest

from app.domain.bookings import price_booking
from app.domain.errors import InvalidPriceError, InvalidTicketCountError


def test_single_ticket_total_equals_unit_price() -> None:
    priced = price_booking(unit_price_cents=4500, tickets=1)

    assert priced.unit_price_cents == 4500
    assert priced.total_cents == 4500


def test_multiple_tickets_total_is_unit_price_times_count() -> None:
    priced = price_booking(unit_price_cents=4500, tickets=3)

    assert priced.unit_price_cents == 4500
    assert priced.total_cents == 13500


def test_total_is_exact_integer_arithmetic_with_no_rounding() -> None:
    # 0.10 + 0.20 is not exactly 0.30 in binary floating point. Integer cents avoid this.
    priced = price_booking(unit_price_cents=10, tickets=3)

    assert priced.total_cents == 30
    assert isinstance(priced.total_cents, int)


def test_snapshot_keeps_the_price_it_was_created_with() -> None:
    original = price_booking(unit_price_cents=4500, tickets=2)

    # A later event price change creates a new quote; the earlier snapshot is unchanged.
    later = price_booking(unit_price_cents=9000, tickets=2)

    assert original.unit_price_cents == 4500
    assert original.total_cents == 9000
    assert later.total_cents == 18000


def test_snapshot_is_immutable() -> None:
    priced = price_booking(unit_price_cents=4500, tickets=2)

    with pytest.raises(dataclasses.FrozenInstanceError):
        priced.unit_price_cents = 1  # type: ignore[misc]


@pytest.mark.parametrize("price", [0, -1, -4500])
def test_rejects_zero_or_negative_prices(price: int) -> None:
    with pytest.raises(InvalidPriceError):
        price_booking(unit_price_cents=price, tickets=1)


@pytest.mark.parametrize("price", [45.0, 4500.5, "4500", None, True])
def test_rejects_prices_that_are_not_whole_cents(price: object) -> None:
    with pytest.raises(InvalidPriceError):
        price_booking(unit_price_cents=price, tickets=1)  # type: ignore[arg-type]


@pytest.mark.parametrize("tickets", [0, -2, 1.5, True])
def test_rejects_invalid_quantities_using_the_ticket_count_rule(tickets: object) -> None:
    with pytest.raises(InvalidTicketCountError):
        price_booking(unit_price_cents=4500, tickets=tickets)  # type: ignore[arg-type]
