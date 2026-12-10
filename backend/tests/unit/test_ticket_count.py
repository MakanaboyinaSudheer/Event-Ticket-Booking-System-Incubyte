"""BR-02: ticket count rules (document 1, section 1.5; test cases TC-B01, TC-B02, TC-B04, TC-B08).

Ticket count must be a whole number of at least 1 and must not exceed seats available.
Invalid requests are rejected and seats available must not change.
"""

import pytest

from app.domain.bookings import validate_ticket_count
from app.domain.errors import InvalidTicketCountError, SeatsInsufficientError


@pytest.mark.parametrize("tickets", [0, -1, -25])
def test_rejects_zero_or_negative_ticket_counts(tickets: int) -> None:
    with pytest.raises(InvalidTicketCountError):
        validate_ticket_count(tickets, seats_available=10)


@pytest.mark.parametrize("tickets", [1.5, "2", None, True])
def test_rejects_values_that_are_not_whole_numbers(tickets: object) -> None:
    with pytest.raises(InvalidTicketCountError):
        validate_ticket_count(tickets, seats_available=10)  # type: ignore[arg-type]


def test_rejects_more_tickets_than_seats_available() -> None:
    with pytest.raises(SeatsInsufficientError) as error:
        validate_ticket_count(11, seats_available=10)

    assert error.value.requested == 11
    assert error.value.available == 10


def test_accepts_exactly_the_seats_available() -> None:
    validate_ticket_count(2, seats_available=2)


def test_accepts_a_single_ticket_when_one_seat_remains() -> None:
    validate_ticket_count(1, seats_available=1)
