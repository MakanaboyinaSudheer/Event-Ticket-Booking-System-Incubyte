"""Booking rules (document 1, section 1.5).

Pure functions with no framework or database imports, so they can be tested
without I/O (ADR-001, document 2, section 2.1).
"""

from app.domain.errors import InvalidTicketCountError, SeatsInsufficientError


def validate_ticket_count(tickets: object, seats_available: int) -> None:
    """Check a requested ticket count against BR-02.

    The count must be a whole number (not a bool, float, or string) of at least 1,
    and must not exceed the seats currently available.

    Raises:
        InvalidTicketCountError: the count is not a whole number of at least 1.
        SeatsInsufficientError: the count is larger than the seats available.
    """
    if isinstance(tickets, bool) or not isinstance(tickets, int):
        raise InvalidTicketCountError("Ticket count must be a whole number.")

    if tickets < 1:
        raise InvalidTicketCountError("Ticket count must be at least 1.")

    if tickets > seats_available:
        raise SeatsInsufficientError(requested=tickets, available=seats_available)
