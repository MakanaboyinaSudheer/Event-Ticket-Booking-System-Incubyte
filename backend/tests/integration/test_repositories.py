"""Repository integration tests against MySQL (TC-B21, TC-B22, BR-01, BR-04, BR-10, ADR-004)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.bookings import BookingStatus
from app.models.event import EventCategory
from app.models.user import UserRole
from app.repositories.booking_repository import BookingRepository
from app.repositories.errors import DuplicateEmailError, DuplicateEventCodeError
from app.repositories.event_repository import EventRepository
from app.repositories.user_repository import UserRepository


def test_user_repository_creates_lowercased_email_and_rejects_duplicates(
    db_session: Session,
) -> None:
    repo = UserRepository(db_session)
    created = repo.create(
        name="Alice",
        email="Alice@Example.COM",
        password_hash="$2b$12$hashedpassword",
        role=UserRole.USER,
    )
    db_session.commit()

    assert created.id > 0
    assert created.email == "alice@example.com"
    assert created.role is UserRole.USER

    fetched = repo.get_by_email("ALICE@example.com")
    assert fetched is not None
    assert fetched.id == created.id

    with pytest.raises(DuplicateEmailError):
        repo.create(
            name="Alice Clone",
            email="alice@example.com",
            password_hash="$2b$12$other",
            role=UserRole.USER,
        )
        db_session.flush()
    db_session.rollback()


def test_event_repository_crud_upcoming_and_search(db_session: Session) -> None:
    repo = EventRepository(db_session)
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    past = repo.create(
        event_code="PAST-1",
        name="Past Show",
        venue="Old Arena",
        category=EventCategory.CONCERT,
        starts_at=now - timedelta(hours=1),
        price_cents=2000,
        total_seats=50,
    )
    upcoming_a = repo.create(
        event_code="CONF-1",
        name="PyCon Summit",
        venue="Convention Center",
        category=EventCategory.CONFERENCE,
        starts_at=now + timedelta(days=2),
        price_cents=5000,
        total_seats=100,
    )
    upcoming_b = repo.create(
        event_code="SPRT-1",
        name="City Derby",
        venue="National Stadium",
        category=EventCategory.SPORTS,
        starts_at=now + timedelta(days=5),
        price_cents=3000,
        total_seats=200,
    )
    db_session.commit()

    assert past.seats_available == 50
    items, total = repo.list_upcoming(now=now, page=1, limit=10)
    assert total == 2
    assert [item.event_code for item in items] == ["CONF-1", "SPRT-1"]

    by_category, cat_total = repo.search(
        now=now,
        category=EventCategory.CONFERENCE,
        min_price_cents=4000,
        max_price_cents=6000,
    )
    assert cat_total == 1
    assert by_category[0].id == upcoming_a.id

    by_name, name_total = repo.search(now=now, name="derby")
    assert name_total == 1
    assert by_name[0].id == upcoming_b.id

    with pytest.raises(DuplicateEventCodeError):
        repo.create(
            event_code="CONF-1",
            name="Duplicate Code",
            venue="Elsewhere",
            category=EventCategory.THEATRE,
            starts_at=now + timedelta(days=3),
            price_cents=1000,
            total_seats=10,
        )
        db_session.flush()
    db_session.rollback()


def test_event_repository_atomic_seat_reserve_release_and_add_seats(db_session: Session) -> None:
    repo = EventRepository(db_session)
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    event = repo.create(
        event_code="SEAT-1",
        name="Seat Test",
        venue="Hall",
        category=EventCategory.THEATRE,
        starts_at=now + timedelta(days=1),
        price_cents=2500,
        total_seats=5,
    )
    db_session.commit()

    # Reserve 3 of 5
    assert repo.reserve_seats_atomic(event_id=event.id, tickets=3, now=now) is True
    # Attempting 3 more fails (only 2 left)
    assert repo.reserve_seats_atomic(event_id=event.id, tickets=3, now=now) is False
    # Attempting after start time fails
    assert (
        repo.reserve_seats_atomic(
            event_id=event.id,
            tickets=1,
            now=now + timedelta(days=1),
        )
        is False
    )

    after_reserve = repo.get_by_id(event.id)
    assert after_reserve is not None
    assert after_reserve.seats_available == 2

    # Release 3 restores to 5, releasing more than capacity returns False
    assert repo.release_seats_atomic(event_id=event.id, tickets=3) is True
    assert repo.release_seats_atomic(event_id=event.id, tickets=1) is False

    # Add 10 seats increases both total and available
    added = repo.add_seats(event_id=event.id, seats=10)
    db_session.commit()
    assert added is not None
    assert added.total_seats == 15
    assert added.seats_available == 15


def test_booking_repository_persists_fields_and_preserves_price_snapshot(
    db_session: Session,
) -> None:
    """TC-B21 & TC-B22: all booking fields saved; later price edit leaves booking unchanged."""
    users = UserRepository(db_session)
    events = EventRepository(db_session)
    bookings = BookingRepository(db_session)
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)

    user = users.create("Bob", "bob@test.local", "$2b$12$hash", UserRole.USER)
    event = events.create(
        event_code="SNAP-1",
        name="Price Snapshot Show",
        venue="Arena",
        category=EventCategory.CONCERT,
        starts_at=now + timedelta(days=7),
        price_cents=4500,
        total_seats=20,
    )
    db_session.flush()

    created = bookings.create(
        user_id=user.id,
        event_id=event.id,
        tickets=2,
        unit_price_cents=4500,
        total_cents=9000,
        booked_at=now,
        idempotency_key="idem-123",
    )
    db_session.commit()

    # TC-B21: verify stored fields
    loaded = bookings.get_by_id(created.id)
    assert loaded is not None
    assert loaded.user_id == user.id
    assert loaded.event_id == event.id
    assert loaded.tickets == 2
    assert loaded.unit_price_cents == 4500
    assert loaded.total_cents == 9000
    assert loaded.status is BookingStatus.CONFIRMED
    assert loaded.booked_at == now
    assert loaded.cancelled_at is None

    # TC-B22: update event price; existing booking retains original unit_price_cents
    events.update(
        event_id=event.id,
        event_code=event.event_code,
        name=event.name,
        venue=event.venue,
        category=event.category,
        starts_at=event.starts_at,
        price_cents=9900,
        total_seats=event.total_seats,
        seats_available=event.seats_available,
    )
    db_session.commit()

    after_price_change = bookings.get_by_id(created.id)
    assert after_price_change is not None
    assert after_price_change.unit_price_cents == 4500
    assert after_price_change.total_cents == 9000

    assert events.count_confirmed_bookings(event.id) == 1

    # ON DELETE RESTRICT prevents deleting event with bookings at DB level
    with pytest.raises(IntegrityError):
        events.delete(event.id)
        db_session.flush()
    db_session.rollback()

    # Cancel booking
    cancelled_at = now + timedelta(hours=1)
    cancelled = bookings.mark_cancelled(created.id, cancelled_at=cancelled_at)
    db_session.commit()
    assert cancelled is not None
    assert cancelled.status is BookingStatus.CANCELLED
    assert cancelled.cancelled_at == cancelled_at
    assert events.count_confirmed_bookings(event.id) == 0
