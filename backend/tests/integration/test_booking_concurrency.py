"""Concurrency tests proving zero overselling under parallel requests (TC-B09, TC-N01)."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from sqlalchemy import Engine, func, select, text

from app.domain.bookings import BookingStatus
from app.domain.errors import SeatsInsufficientError
from app.domain.records import EventCategory, UserRole
from app.infrastructure.database import create_session_factory
from app.models.booking import BookingModel
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository
from app.repositories.user_repository import UserRepository
from app.security.passwords import hash_password
from app.services.booking_service import BookingService
from tests.support.fixed_clock import FixedClock


def _run_concurrent_booking_round(
    engine: Engine,
    *,
    total_seats: int,
    tickets_per_request: int,
    num_users: int,
) -> tuple[int, int, int, int]:
    """Run one barrier-synchronized concurrent booking round and return summary counts."""
    session_factory = create_session_factory(engine)
    clock = FixedClock(datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC))

    with session_factory() as setup_session:
        user_repo = UserRepository(setup_session)
        event_repo = EventRepository(setup_session)
        user_ids = [
            user_repo.create(
                name=f"Concurrent {i}",
                email=f"conc-{i}@test.local",
                password_hash=hash_password("Password123"),
                role=UserRole.USER,
            ).id
            for i in range(num_users)
        ]
        event = event_repo.create(
            event_code="CONC-ROUND",
            name="Hot Concert",
            venue="Arena",
            category=EventCategory.CONCERT,
            starts_at=clock.now() + timedelta(days=5),
            price_cents=5000,
            total_seats=total_seats,
        )
        setup_session.commit()
        event_id = event.id

    barrier = threading.Barrier(num_users)

    def _worker(uid: int) -> str:
        barrier.wait(timeout=10)
        with session_factory() as session:
            service = BookingService(
                event_repo=EventRepository(session),
                booking_repo=BookingRepository(session),
                session=session,
                clock=clock,
            )
            try:
                service.book_tickets(user_id=uid, event_id=event_id, tickets=tickets_per_request)
                return "ok"
            except SeatsInsufficientError:
                return "insufficient"

    try:
        with ThreadPoolExecutor(max_workers=num_users) as pool:
            outcomes = list(pool.map(_worker, user_ids))

        with session_factory() as verify_session:
            event_after = EventRepository(verify_session).get_by_id(event_id)
            assert event_after is not None
            confirmed_count = int(
                verify_session.scalar(
                    select(func.count())
                    .select_from(BookingModel)
                    .where(
                        BookingModel.event_id == event_id,
                        BookingModel.status == BookingStatus.CONFIRMED,
                    )
                )
                or 0
            )
            summed_tickets = int(
                verify_session.scalar(
                    select(func.coalesce(func.sum(BookingModel.tickets), 0)).where(
                        BookingModel.event_id == event_id,
                        BookingModel.status == BookingStatus.CONFIRMED,
                    )
                )
                or 0
            )
            ok_count = outcomes.count("ok")
            rejected_count = outcomes.count("insufficient")
            assert ok_count == confirmed_count
            assert summed_tickets == event_after.total_seats - event_after.seats_available
            return ok_count, rejected_count, event_after.seats_available, summed_tickets
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM bookings"))
            conn.execute(text("DELETE FROM events"))
            conn.execute(text("DELETE FROM users"))


def test_concurrent_bookings_never_oversell_across_20_runs(db_engine: Engine) -> None:
    """TC-B09 & TC-N01: 10 users compete for 5 seats, repeated 20 times -> 0 oversells."""
    for _ in range(20):
        ok_count, rejected_count, seats_left, summed_tickets = _run_concurrent_booking_round(
            db_engine,
            total_seats=5,
            tickets_per_request=1,
            num_users=10,
        )
        assert ok_count == 5
        assert rejected_count == 5
        assert seats_left == 0
        assert summed_tickets == 5


def test_concurrent_multi_ticket_bookings_stop_at_remaining_remainder(db_engine: Engine) -> None:
    """TC-N01b: 10 requests for 2 tickets each against 7 seats -> 3 succeed, 1 seat remains."""
    ok_count, rejected_count, seats_left, summed_tickets = _run_concurrent_booking_round(
        db_engine,
        total_seats=7,
        tickets_per_request=2,
        num_users=10,
    )
    assert ok_count == 3
    assert rejected_count == 7
    assert seats_left == 1
    assert summed_tickets == 6
