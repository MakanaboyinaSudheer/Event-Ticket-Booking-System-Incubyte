"""Event persistence repository."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.bookings import BookingStatus
from app.domain.records import DashboardStats, EventCategory, EventRecord, EventStatus
from app.models.booking import BookingModel
from app.models.event import EventModel
from app.repositories.errors import DuplicateEventCodeError


def event_to_record(model: EventModel) -> EventRecord:
    """Convert an EventModel ORM instance into a pure domain EventRecord."""
    return EventRecord(
        id=model.id,
        event_code=model.event_code,
        name=model.name,
        venue=model.venue,
        category=EventCategory(model.category),
        starts_at=model.starts_at,
        price_cents=model.price_cents,
        total_seats=model.total_seats,
        seats_available=model.seats_available,
        status=EventStatus(model.status),
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class EventRepository:
    """SQLAlchemy-backed repository for events and atomic seat operations."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create(
        self,
        *,
        event_code: str,
        name: str,
        venue: str,
        category: EventCategory,
        starts_at: datetime,
        price_cents: int,
        total_seats: int,
        status: EventStatus = EventStatus.PUBLISHED,
    ) -> EventRecord:
        model = EventModel(
            event_code=event_code.strip(),
            name=name.strip(),
            venue=venue.strip(),
            category=category,
            starts_at=starts_at,
            price_cents=price_cents,
            total_seats=total_seats,
            seats_available=total_seats,
            status=status,
        )
        self._session.add(model)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateEventCodeError("An event with this event code already exists.") from exc
        return event_to_record(model)

    def get_by_id(self, event_id: int) -> EventRecord | None:
        # populate_existing prevents stale identity-map reads after atomic Core UPDATEs.
        stmt = (
            select(EventModel)
            .where(EventModel.id == event_id)
            .execution_options(populate_existing=True)
        )
        model = self._session.scalars(stmt).first()
        return event_to_record(model) if model is not None else None

    def get_by_code(self, event_code: str) -> EventRecord | None:
        stmt = select(EventModel).where(EventModel.event_code == event_code.strip())
        model = self._session.scalars(stmt).first()
        return event_to_record(model) if model is not None else None

    def list_upcoming(
        self,
        *,
        now: datetime,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[EventRecord], int]:
        return self.search(now=now, upcoming_only=True, page=page, limit=limit)

    def search(
        self,
        *,
        now: datetime,
        name: str | None = None,
        venue: str | None = None,
        category: EventCategory | None = None,
        from_dt: datetime | None = None,
        to_dt: datetime | None = None,
        min_price_cents: int | None = None,
        max_price_cents: int | None = None,
        upcoming_only: bool = True,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[EventRecord], int]:
        filters = []
        if upcoming_only:
            filters.append(EventModel.starts_at > now)
        if name is not None and name.strip():
            filters.append(EventModel.name.ilike(f"%{name.strip()}%"))
        if venue is not None and venue.strip():
            filters.append(EventModel.venue.ilike(f"%{venue.strip()}%"))
        if category is not None:
            filters.append(EventModel.category == category)
        if from_dt is not None:
            filters.append(EventModel.starts_at >= from_dt)
        if to_dt is not None:
            filters.append(EventModel.starts_at <= to_dt)
        if min_price_cents is not None:
            filters.append(EventModel.price_cents >= min_price_cents)
        if max_price_cents is not None:
            filters.append(EventModel.price_cents <= max_price_cents)

        count_stmt = select(func.count()).select_from(EventModel).where(*filters)
        total = int(self._session.scalar(count_stmt) or 0)

        offset = (page - 1) * limit
        rows_stmt = (
            select(EventModel)
            .where(*filters)
            .order_by(EventModel.starts_at.asc(), EventModel.id.asc())
            .offset(offset)
            .limit(limit)
        )
        rows = list(self._session.scalars(rows_stmt).all())
        return ([event_to_record(row) for row in rows], total)

    def update(
        self,
        event_id: int,
        *,
        event_code: str,
        name: str,
        venue: str,
        category: EventCategory,
        starts_at: datetime,
        price_cents: int,
        total_seats: int,
        seats_available: int,
        status: EventStatus | None = None,
    ) -> EventRecord | None:
        model = self._session.get(EventModel, event_id)
        if model is None:
            return None
        model.event_code = event_code.strip()
        model.name = name.strip()
        model.venue = venue.strip()
        model.category = category
        model.starts_at = starts_at
        model.price_cents = price_cents
        model.total_seats = total_seats
        model.seats_available = seats_available
        if status is not None:
            model.status = status
        model.updated_at = datetime.now(UTC)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise DuplicateEventCodeError("An event with this event code already exists.") from exc
        return event_to_record(model)

    def delete(self, event_id: int) -> bool:
        model = self._session.get(EventModel, event_id)
        if model is None:
            return False
        self._session.delete(model)
        self._session.flush()
        return True

    def count_confirmed_bookings(self, event_id: int) -> int:
        stmt = (
            select(func.count())
            .select_from(BookingModel)
            .where(
                BookingModel.event_id == event_id,
                BookingModel.status == BookingStatus.CONFIRMED,
            )
        )
        return int(self._session.scalar(stmt) or 0)

    def add_seats(self, event_id: int, seats: int) -> EventRecord | None:
        stmt = (
            update(EventModel)
            .where(EventModel.id == event_id)
            .values(
                total_seats=EventModel.total_seats + seats,
                seats_available=EventModel.seats_available + seats,
                updated_at=datetime.now(UTC),
            )
        )
        result = cast(CursorResult[Any], self._session.execute(stmt))
        if (result.rowcount or 0) == 0:
            return None
        return self.get_by_id(event_id)

    def reserve_seats_atomic(self, *, event_id: int, tickets: int, now: datetime) -> bool:
        """Atomically deduct seats only if the event hasn't started and enough seats remain."""
        stmt = (
            update(EventModel)
            .where(
                EventModel.id == event_id,
                EventModel.starts_at > now,
                EventModel.seats_available >= tickets,
                EventModel.status.in_(["published", "booking_open"]),
            )
            .values(
                seats_available=EventModel.seats_available - tickets,
                updated_at=datetime.now(UTC),
            )
        )
        result = cast(CursorResult[Any], self._session.execute(stmt))
        return (result.rowcount or 0) == 1

    def release_seats_atomic(self, *, event_id: int, tickets: int) -> bool:
        """Atomically return cancelled seats bounded by total_seats."""
        stmt = (
            update(EventModel)
            .where(
                EventModel.id == event_id,
                EventModel.seats_available + tickets <= EventModel.total_seats,
            )
            .values(
                seats_available=EventModel.seats_available + tickets,
                updated_at=datetime.now(UTC),
            )
        )
        result = cast(CursorResult[Any], self._session.execute(stmt))
        return (result.rowcount or 0) == 1

    def get_dashboard_stats(self) -> DashboardStats:
        """Compute database-wide event capacity and confirmed-booking aggregates."""
        total_events, total_capacity, total_available = self._session.execute(
            select(
                func.count(EventModel.id),
                func.coalesce(func.sum(EventModel.total_seats), 0),
                func.coalesce(func.sum(EventModel.seats_available), 0),
            )
        ).one()
        booked_stmt = select(func.coalesce(func.sum(BookingModel.tickets), 0)).where(
            BookingModel.status == BookingStatus.CONFIRMED
        )
        total_booked = int(self._session.scalar(booked_stmt) or 0)
        return DashboardStats(
            total_events=int(total_events or 0),
            total_capacity=int(total_capacity or 0),
            total_booked=total_booked,
            total_available=int(total_available or 0),
        )
