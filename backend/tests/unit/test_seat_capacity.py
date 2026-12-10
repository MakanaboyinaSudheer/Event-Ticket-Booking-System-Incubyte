"""BR-10 and BR-12: seat capacity invariants (document 1, section 1.5).

BR-10: seats available never exceed total seats and never fall below zero.
BR-12: capacity cannot be reduced below the number of seats already booked.
Also covers FR-09 (booking reserves seats), FR-10 (add seats), and BR-07 (cancellation
releases seats).

Booked seats are derived as total minus available, so they always match the
confirmed bookings when the inventory is changed only through these operations.
"""

import dataclasses

import pytest

from app.domain.errors import (
    InvalidSeatCountError,
    SeatInvariantError,
    SeatsBelowBookedError,
    SeatsInsufficientError,
)
from app.domain.seats import SeatInventory


def test_rejects_available_seats_above_total() -> None:
    with pytest.raises(SeatInvariantError):
        SeatInventory(total_seats=5, seats_available=6)


def test_rejects_negative_available_seats() -> None:
    with pytest.raises(SeatInvariantError):
        SeatInventory(total_seats=5, seats_available=-1)


def test_rejects_negative_total_seats() -> None:
    with pytest.raises(SeatInvariantError):
        SeatInventory(total_seats=-1, seats_available=0)


def test_reserving_seats_reduces_available_seats() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=10)

    after = inventory.reserve(3)

    assert after.seats_available == 7
    assert after.total_seats == 10


def test_reserving_exactly_the_available_seats_leaves_none() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=2)

    after = inventory.reserve(2)

    assert after.seats_available == 0


def test_reserving_more_than_available_is_rejected_and_inventory_is_unchanged() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=1)

    with pytest.raises(SeatsInsufficientError) as error:
        inventory.reserve(2)

    assert error.value.available == 1
    assert inventory == SeatInventory(total_seats=10, seats_available=1)


@pytest.mark.parametrize("count", [0, -1])
def test_reserving_a_non_positive_count_is_rejected(count: int) -> None:
    inventory = SeatInventory(total_seats=10, seats_available=10)

    with pytest.raises(InvalidSeatCountError):
        inventory.reserve(count)


def test_releasing_seats_after_cancellation_restores_availability() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=7)

    after = inventory.release(3)

    assert after.seats_available == 10


def test_releasing_more_seats_than_total_is_an_invariant_violation() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=9)

    with pytest.raises(SeatInvariantError):
        inventory.release(2)


def test_capacity_reduction_with_existing_bookings_keeps_available_consistent() -> None:
    # 10 seats, 4 booked (6 available). Reduce capacity to 7: 3 remain free.
    inventory = SeatInventory(total_seats=10, seats_available=6)

    after = inventory.change_total(7)

    assert after.total_seats == 7
    assert after.seats_available == 3


def test_capacity_can_be_reduced_to_exactly_the_booked_count() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=6)

    after = inventory.change_total(4)

    assert after.total_seats == 4
    assert after.seats_available == 0


def test_capacity_reduction_below_booked_seats_is_rejected() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=6)  # 4 booked

    with pytest.raises(SeatsBelowBookedError):
        inventory.change_total(3)


def test_capacity_increase_adds_seats_to_available() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=6)

    after = inventory.change_total(15)

    assert after.total_seats == 15
    assert after.seats_available == 11


def test_add_seats_increases_both_total_and_available() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=6)

    after = inventory.add_seats(50)

    assert after.total_seats == 60
    assert after.seats_available == 56


@pytest.mark.parametrize("count", [0, -5])
def test_add_seats_rejects_non_positive_counts(count: int) -> None:
    inventory = SeatInventory(total_seats=10, seats_available=10)

    with pytest.raises(InvalidSeatCountError):
        inventory.add_seats(count)


def test_invariants_hold_across_a_sequence_of_operations() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=10)
    steps = [
        lambda inv: inv.reserve(4),
        lambda inv: inv.reserve(6),
        lambda inv: inv.release(4),
        lambda inv: inv.change_total(8),
        lambda inv: inv.add_seats(5),
        lambda inv: inv.change_total(6),  # exactly the 6 seats still booked (BR-12 boundary)
    ]

    for step in steps:
        inventory = step(inventory)
        assert 0 <= inventory.seats_available <= inventory.total_seats


def test_inventory_is_immutable() -> None:
    inventory = SeatInventory(total_seats=10, seats_available=10)

    with pytest.raises(dataclasses.FrozenInstanceError):
        inventory.seats_available = 0  # type: ignore[misc]
