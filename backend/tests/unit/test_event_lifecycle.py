import pytest

from app.domain.events import ensure_event_state_can_book, transition_event_status
from app.domain.records import EventStatus


def test_event_status_transition_to_booking_open_is_allowed() -> None:
    assert (
        transition_event_status(
            EventStatus.PUBLISHED,
            EventStatus.BOOKING_OPEN,
        )
        == EventStatus.BOOKING_OPEN
    )


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (EventStatus.CANCELLED, EventStatus.PUBLISHED),
        (EventStatus.COMPLETED, EventStatus.BOOKING_OPEN),
        (EventStatus.ARCHIVED, EventStatus.DRAFT),
        (EventStatus.DRAFT, EventStatus.ARCHIVED),
    ],
)
def test_unsafe_event_status_transitions_are_rejected(
    current: EventStatus,
    target: EventStatus,
) -> None:
    with pytest.raises(ValueError):
        transition_event_status(current, target)


def test_only_open_event_can_be_booked() -> None:
    ensure_event_state_can_book(EventStatus.BOOKING_OPEN)
    ensure_event_state_can_book(EventStatus.PUBLISHED)
    with pytest.raises(ValueError):
        ensure_event_state_can_book(EventStatus.DRAFT)
