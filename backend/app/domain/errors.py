"""Typed domain errors.

The HTTP layer maps each error to the response codes listed in document 2, section 2.5.
Domain code raises these errors and never builds HTTP responses itself.
"""


class DomainError(Exception):
    """Base class for all business-rule violations."""

    code: str = "DOMAIN_ERROR"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InvalidTicketCountError(DomainError):
    """BR-02: ticket count must be a whole number of at least 1."""

    code = "INVALID_TICKET_COUNT"


class InvalidPriceError(DomainError):
    """BR-04: a price must be a whole number of cents greater than zero (ADR-003).

    Mapped to VALIDATION_ERROR at the HTTP layer (document 2, section 2.5).
    """

    code = "VALIDATION_ERROR"


class ForbiddenError(DomainError):
    """BR-05: only the user who made a booking can cancel it."""

    code = "FORBIDDEN"


class AlreadyCancelledError(DomainError):
    """BR-08: a booking cannot be cancelled twice."""

    code = "ALREADY_CANCELLED"


class EventStartedError(DomainError):
    """BR-03: an event whose start time has passed cannot be booked (or cancelled, BR-06)."""

    code = "EVENT_STARTED"


class SeatsInsufficientError(DomainError):
    """BR-02: ticket count must not exceed seats available."""

    code = "SEATS_INSUFFICIENT"

    def __init__(self, requested: int, available: int) -> None:
        super().__init__(f"Only {available} seat(s) left for this event.")
        self.requested = requested
        self.available = available
