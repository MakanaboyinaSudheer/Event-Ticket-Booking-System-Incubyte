"""Booking rules (document 1, section 1.5).

Pure functions with no framework or database imports, so they can be tested
without I/O (ADR-001, document 2, section 2.1).
"""

from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum

from app.domain.clock import Clock
from app.domain.errors import (
    AlreadyCancelledError,
    ForbiddenError,
    InvalidPriceError,
    InvalidTicketCountError,
    SeatsInsufficientError,
)
from app.domain.events import ensure_event_not_started


@dataclass(frozen=True, slots=True)
class BookingPrice:
    """Price snapshot for a booking (BR-04). Immutable once created.

    Both values are integer cents (ADR-003).
    """

    unit_price_cents: int
    total_cents: int


class BookingStatus(Enum):
    PENDING = "pending"
    PAYMENT_PENDING = "payment_pending"
    CONFIRMED = "confirmed"
    FAILED = "failed"
    EXPIRED = "expired"
    CANCEL_REQUESTED = "cancel_request"
    CANCELLED = "cancelled"
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"


@dataclass(frozen=True, slots=True)
class BookingRecord:
    """A booking as the domain sees it. Immutable; changes produce a new record."""

    id: int
    user_id: int
    event_id: int
    tickets: int
    unit_price_cents: int
    total_cents: int
    status: BookingStatus
    booked_at: datetime
    cancelled_at: datetime | None
    booking_reference: str | None = None
    expires_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CancellationResult:
    """Outcome of a successful cancellation: the new record and the seats to return (BR-07)."""

    booking: BookingRecord
    seats_returned: int


def require_ticket_quantity(tickets: object) -> int:
    """BR-02 quantity rule: a whole number of at least 1. Returns the validated count."""
    # In Python `bool` subclasses `int` (`True == 1`), so booleans must be rejected first.
    if isinstance(tickets, bool) or not isinstance(tickets, int):
        raise InvalidTicketCountError("Ticket count must be a whole number.")

    if tickets < 1:
        raise InvalidTicketCountError("Ticket count must be at least 1.")

    return tickets


def validate_ticket_count(tickets: object, seats_available: int) -> None:
    """Check a requested ticket count against BR-02.

    The count must be a whole number (not a bool, float, or string) of at least 1,
    and must not exceed the seats currently available.

    Raises:
        InvalidTicketCountError: the count is not a whole number of at least 1.
        SeatsInsufficientError: the count is larger than the seats available.
    """
    count = require_ticket_quantity(tickets)

    if count > seats_available:
        raise SeatsInsufficientError(requested=count, available=seats_available)


def price_booking(unit_price_cents: object, tickets: object) -> BookingPrice:
    """BR-04: snapshot the unit price and calculate the total in integer cents.

    The unit price must be a whole number of cents greater than zero. The quantity
    must satisfy the BR-02 rule. The total is unit price multiplied by ticket count.

    Raises:
        InvalidPriceError: the unit price is not a positive whole number of cents.
        InvalidTicketCountError: the ticket count is not a whole number of at least 1.
    """
    if isinstance(unit_price_cents, bool) or not isinstance(unit_price_cents, int):
        raise InvalidPriceError("Price must be a whole number of cents.")

    if unit_price_cents <= 0:
        raise InvalidPriceError("Price must be greater than zero.")

    count = require_ticket_quantity(tickets)

    return BookingPrice(
        unit_price_cents=unit_price_cents,
        total_cents=unit_price_cents * count,
    )


def cancel_booking(
    booking: BookingRecord,
    requester_id: int,
    event_starts_at: datetime,
    clock: Clock,
) -> CancellationResult:
    """Cancel a booking under BR-05 to BR-08 and return the seats to release (BR-07).

    Checks run in this order: ownership (BR-05), not already cancelled (BR-08), and the
    event has not started (BR-06). The original record is never modified. A rejected
    cancellation raises before anything is returned, so no partial state is produced.

    Raises:
        ForbiddenError: the requester did not make the booking.
        AlreadyCancelledError: the booking is already cancelled.
        EventStartedError: the event start time is not later than now.
    """
    if booking.user_id != requester_id:
        raise ForbiddenError("Only the person who made this booking can cancel it.")

    if booking.status is BookingStatus.CANCELLED:
        raise AlreadyCancelledError("This booking has already been cancelled.")
    if booking.status is not BookingStatus.CONFIRMED:
        raise AlreadyCancelledError("Only confirmed bookings can be cancelled.")

    ensure_event_not_started(event_starts_at, clock)

    cancelled = replace(
        booking,
        status=BookingStatus.CANCELLED,
        cancelled_at=clock.now(),
    )
    return CancellationResult(booking=cancelled, seats_returned=booking.tickets)
