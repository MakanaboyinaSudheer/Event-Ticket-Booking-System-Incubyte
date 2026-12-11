"""Typed domain errors.

The HTTP layer maps each error to the response codes listed in document 2, section 2.5.
Domain code raises these errors and never builds HTTP responses itself.
"""


class DomainError(Exception):
    """Base class for all business-rule violations."""

    code: str = "DOMAIN_ERROR"

    def __init__(self, message: str, *, details: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details


class ValidationError(DomainError):
    """Input or domain validation failure."""

    code = "VALIDATION_ERROR"


class UnauthenticatedError(DomainError):
    """Missing, invalid, or expired authentication token."""

    code = "UNAUTHENTICATED"


class InvalidCredentialsError(DomainError):
    """Wrong email or password during login."""

    code = "INVALID_CREDENTIALS"


class NotFoundError(DomainError):
    """Requested resource does not exist."""

    code = "NOT_FOUND"


class EventCodeExistsError(DomainError):
    """BR-01: event code already belongs to another event."""

    code = "EVENT_CODE_EXISTS"


class IdempotencyConflictError(DomainError):
    """Same Idempotency-Key reused with a different request payload."""

    code = "IDEMPOTENCY_CONFLICT"


class RateLimitedError(DomainError):
    """Too many requests sent to a rate-limited endpoint."""

    code = "RATE_LIMITED"


class RateLimiterUnavailableError(DomainError):
    """Rate-limiter backend is unavailable under fail-closed policy."""

    code = "RATE_LIMITER_UNAVAILABLE"


class InvalidTicketCountError(DomainError):
    """BR-02: ticket count must be a whole number of at least 1."""

    code = "INVALID_TICKET_COUNT"


class InvalidSeatCountError(DomainError):
    """A seat count (reservation, release, or added seats) must be a whole number of at least 1."""

    code = "VALIDATION_ERROR"


class SeatInvariantError(DomainError):
    """BR-10: seat state is inconsistent (available outside 0..total).

    Indicates a defect, not bad input, so it is reported as an internal error.
    """

    code = "INTERNAL_ERROR"


class SeatsBelowBookedError(DomainError):
    """BR-12: capacity cannot be reduced below the number of seats already booked."""

    code = "SEATS_BELOW_BOOKED"

    def __init__(self, requested_total: int, booked: int) -> None:
        super().__init__(
            f"Capacity cannot be below the {booked} seat(s) already booked.",
            details={"requested_total": requested_total, "booked": booked},
        )
        self.requested_total = requested_total
        self.booked = booked


class InvalidPriceError(DomainError):
    """BR-04: a price must be a whole number of cents greater than zero (ADR-003).

    Mapped to VALIDATION_ERROR at the HTTP layer (document 2, section 2.5).
    """

    code = "VALIDATION_ERROR"


class EventHasBookingsError(DomainError):
    """BR-11: an event with confirmed bookings cannot be deleted."""

    code = "EVENT_HAS_BOOKINGS"

    def __init__(self, confirmed_booking_count: int) -> None:
        super().__init__("This event has confirmed bookings and cannot be deleted.")
        self.confirmed_booking_count = confirmed_booking_count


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
        super().__init__(
            f"Only {available} seat(s) left for this event.",
            details={"requested": requested, "available": available},
        )
        self.requested = requested
        self.available = available
