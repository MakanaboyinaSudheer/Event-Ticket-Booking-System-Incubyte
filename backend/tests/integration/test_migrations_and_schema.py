"""Migration and schema constraint integration tests (TC-M01, TC-M02, TC-B23, TC-B24, TC-E02b)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from sqlalchemy import inspect, text
from sqlalchemy.exc import DataError, IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.config import Settings
from app.infrastructure.database import create_db_engine
from app.models.event import EventCategory, EventModel
from tests.integration.conftest import make_alembic_config


def test_migrations_apply_and_downgrade_cleanly_on_empty_database(
    test_settings: Settings,
) -> None:
    """TC-M01 & TC-M02: upgrade head creates tables; downgrade base removes them."""
    cfg = make_alembic_config(test_settings.database_url)
    engine = create_db_engine(test_settings.database_url)
    try:
        command.downgrade(cfg, "base")
        assert set(inspect(engine).get_table_names()) - {"alembic_version"} == set()

        command.upgrade(cfg, "head")
        tables = set(inspect(engine).get_table_names())
        assert {"users", "events", "bookings"}.issubset(tables)

        command.downgrade(cfg, "base")
        assert set(inspect(engine).get_table_names()) - {"alembic_version"} == set()

        command.upgrade(cfg, "head")
        assert {"users", "events", "bookings"}.issubset(set(inspect(engine).get_table_names()))
    finally:
        engine.dispose()


def test_database_rejects_negative_seats_available(db_session: Session) -> None:
    """TC-B23: MySQL unsigned / check constraint rejects negative seats_available."""
    starts_at = datetime.now(UTC) + timedelta(days=5)
    event = EventModel(
        event_code="NEG-001",
        name="Constraint Test",
        venue="Main Hall",
        category=EventCategory.CONCERT,
        starts_at=starts_at,
        price_cents=2500,
        total_seats=10,
        seats_available=10,
    )
    db_session.add(event)
    db_session.commit()

    with pytest.raises((DataError, IntegrityError, OperationalError)):
        db_session.execute(
            text("UPDATE events SET seats_available = -1 WHERE id = :id"),
            {"id": event.id},
        )
        db_session.commit()
    db_session.rollback()

    refreshed = db_session.get(EventModel, event.id)
    assert refreshed is not None
    assert refreshed.seats_available == 10


def test_database_rejects_seats_available_above_total_seats(db_session: Session) -> None:
    """TC-B24: CHECK constraint rejects seats_available > total_seats."""
    starts_at = datetime.now(UTC) + timedelta(days=5)
    event = EventModel(
        event_code="CAP-001",
        name="Capacity Constraint Test",
        venue="Main Hall",
        category=EventCategory.CONFERENCE,
        starts_at=starts_at,
        price_cents=3500,
        total_seats=10,
        seats_available=10,
    )
    db_session.add(event)
    db_session.commit()

    with pytest.raises((DataError, IntegrityError, OperationalError)):
        db_session.execute(
            text("UPDATE events SET seats_available = 11 WHERE id = :id"),
            {"id": event.id},
        )
        db_session.commit()
    db_session.rollback()

    refreshed = db_session.get(EventModel, event.id)
    assert refreshed is not None
    assert refreshed.seats_available == 10


def test_database_unique_index_rejects_duplicate_event_code(db_session: Session) -> None:
    """TC-E02b: UNIQUE constraint on event_code prevents duplicate codes at DB level."""
    starts_at = datetime.now(UTC) + timedelta(days=3)
    first = EventModel(
        event_code="DUP-001",
        name="First Event",
        venue="Hall A",
        category=EventCategory.SPORTS,
        starts_at=starts_at,
        price_cents=1500,
        total_seats=50,
        seats_available=50,
    )
    second = EventModel(
        event_code="DUP-001",
        name="Second Event",
        venue="Hall B",
        category=EventCategory.THEATRE,
        starts_at=starts_at,
        price_cents=2000,
        total_seats=30,
        seats_available=30,
    )
    db_session.add(first)
    db_session.commit()

    db_session.add(second)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
