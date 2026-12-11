"""Seat inventory for an event (BR-10, BR-12; FR-09, FR-10; BR-07).

The inventory is immutable. Every operation returns a new inventory or raises, so a
rejected change never leaves a partially updated state.

Invariant, enforced at construction and after every operation:
    0 <= seats_available <= total_seats
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from app.domain.errors import (
    InvalidSeatCountError,
    SeatInvariantError,
    SeatsBelowBookedError,
    SeatsInsufficientError,
)


def _require_positive_count(count: object) -> int:
    """A seat count used for reserve, release, or add must be a whole number of at least 1."""
    # Reject `bool` explicitly because `bool` subclasses `int` in Python.
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise InvalidSeatCountError("Seat count must be a whole number of at least 1.")
    return count


@dataclass(frozen=True, slots=True)
class SeatInventory:
    total_seats: int
    seats_available: int

    def __post_init__(self) -> None:
        if self.total_seats < 0:
            raise SeatInvariantError("Total seats cannot be negative.")
        if not 0 <= self.seats_available <= self.total_seats:
            raise SeatInvariantError("Seats available must be between zero and total seats.")

    @property
    def booked(self) -> int:
        """Seats currently held by confirmed bookings."""
        return self.total_seats - self.seats_available

    def reserve(self, count: int) -> SeatInventory:
        """Hold seats for a booking (FR-09). Fails without change if not enough remain."""
        _require_positive_count(count)
        if count > self.seats_available:
            raise SeatsInsufficientError(requested=count, available=self.seats_available)
        return replace(self, seats_available=self.seats_available - count)

    def release(self, count: int) -> SeatInventory:
        """Return seats after a cancellation (BR-07). Cannot exceed total capacity."""
        _require_positive_count(count)
        if self.seats_available + count > self.total_seats:
            raise SeatInvariantError("Releasing these seats would exceed total capacity.")
        return replace(self, seats_available=self.seats_available + count)

    def add_seats(self, count: int) -> SeatInventory:
        """Increase capacity and availability together (FR-10)."""
        _require_positive_count(count)
        return replace(
            self,
            total_seats=self.total_seats + count,
            seats_available=self.seats_available + count,
        )

    def change_total(self, new_total: int) -> SeatInventory:
        """Set a new capacity while keeping the booked count (BR-12).

        Booked seats are preserved. Availability becomes the new total minus booked.

        Raises:
            SeatsBelowBookedError: the new total is less than the booked count.
        """
        if isinstance(new_total, bool) or not isinstance(new_total, int) or new_total < 0:
            raise InvalidSeatCountError("Total seats must be a whole number of zero or more.")
        if new_total < self.booked:
            raise SeatsBelowBookedError(requested_total=new_total, booked=self.booked)
        return replace(
            self,
            total_seats=new_total,
            seats_available=new_total - self.booked,
        )
