"""Booking rules (document 1, section 1.5).

Pure functions with no framework or database imports, so they can be tested
without I/O (ADR-001, document 2, section 2.1).
"""

from dataclasses import dataclass

from app.domain.errors import InvalidPriceError, InvalidTicketCountError, SeatsInsufficientError


@dataclass(frozen=True, slots=True)
class BookingPrice:
    """Price snapshot for a booking (BR-04). Immutable once created.

    Both values are integer cents (ADR-003).
    """

    unit_price_cents: int
    total_cents: int


def _require_ticket_quantity(tickets: object) -> int:
    """BR-02 quantity rule: a whole number of at least 1. Returns the validated count."""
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
    count = _require_ticket_quantity(tickets)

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

    count = _require_ticket_quantity(tickets)

    return BookingPrice(
        unit_price_cents=unit_price_cents,
        total_cents=unit_price_cents * count,
    )
