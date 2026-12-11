"""Event management and discovery use cases (FR-04 to FR-08, BR-01, BR-11, BR-12)."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.clock import Clock
from app.domain.errors import (
    EventCodeExistsError,
    EventHasBookingsError,
    NotFoundError,
    ValidationError,
)
from app.domain.events import ensure_event_can_be_deleted
from app.domain.records import DashboardStats, EventCategory, EventRecord
from app.domain.seats import SeatInventory
from app.repositories.errors import DuplicateEventCodeError
from app.repositories.event_repository import EventRepository


class EventService:
    """Coordinates event lifecycle, search, and capacity rules."""

    def __init__(
        self,
        *,
        event_repo: EventRepository,
        session: Session,
        clock: Clock,
    ) -> None:
        self._event_repo = event_repo
        self._session = session
        self._clock = clock

    def create_event(
        self,
        *,
        event_code: str,
        name: str,
        venue: str,
        category: EventCategory,
        starts_at: datetime,
        price_cents: int,
        total_seats: int,
    ) -> EventRecord:
        """Create a new event, rejecting duplicate event codes (BR-01)."""
        try:
            event = self._event_repo.create(
                event_code=event_code,
                name=name,
                venue=venue,
                category=category,
                starts_at=starts_at,
                price_cents=price_cents,
                total_seats=total_seats,
            )
            self._session.commit()
        except DuplicateEventCodeError as exc:
            self._session.rollback()
            raise EventCodeExistsError("An event with this event code already exists.") from exc
        return event

    def get_event(self, event_id: int) -> EventRecord:
        """Return an event by ID or raise NotFoundError."""
        event = self._event_repo.get_by_id(event_id)
        if event is None:
            raise NotFoundError(f"Event {event_id} was not found.")
        return event

    def list_upcoming(self, *, page: int = 1, limit: int = 20) -> tuple[list[EventRecord], int]:
        """List upcoming events relative to the injected clock (FR-05)."""
        return self._event_repo.list_upcoming(
            now=self._clock.now(),
            page=page,
            limit=limit,
        )

    def search_events(
        self,
        *,
        name: str | None = None,
        venue: str | None = None,
        category: EventCategory | None = None,
        from_dt: datetime | None = None,
        to_dt: datetime | None = None,
        min_price_cents: int | None = None,
        max_price_cents: int | None = None,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[EventRecord], int]:
        """Search upcoming events by optional filters, validating range bounds (FR-06)."""
        if from_dt is not None and to_dt is not None and from_dt > to_dt:
            raise ValidationError(
                "'from' date must not be later than 'to' date.",
                details={"field": "from"},
            )
        if (
            min_price_cents is not None
            and max_price_cents is not None
            and min_price_cents > max_price_cents
        ):
            raise ValidationError(
                "'min_price' must not exceed 'max_price'.",
                details={"field": "min_price"},
            )
        return self._event_repo.search(
            now=self._clock.now(),
            name=name,
            venue=venue,
            category=category,
            from_dt=from_dt,
            to_dt=to_dt,
            min_price_cents=min_price_cents,
            max_price_cents=max_price_cents,
            upcoming_only=True,
            page=page,
            limit=limit,
        )

    def update_event(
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
    ) -> EventRecord:
        """Update an event while enforcing unique code (BR-01) and capacity floor (BR-12)."""
        existing = self.get_event(event_id)
        inventory = SeatInventory(
            total_seats=existing.total_seats,
            seats_available=existing.seats_available,
        )
        updated_inventory = inventory.change_total(total_seats)

        try:
            updated = self._event_repo.update(
                event_id,
                event_code=event_code,
                name=name,
                venue=venue,
                category=category,
                starts_at=starts_at,
                price_cents=price_cents,
                total_seats=updated_inventory.total_seats,
                seats_available=updated_inventory.seats_available,
            )
            self._session.commit()
        except DuplicateEventCodeError as exc:
            self._session.rollback()
            raise EventCodeExistsError("An event with this event code already exists.") from exc

        if updated is None:
            raise NotFoundError(f"Event {event_id} was not found.")
        return updated

    def delete_event(self, event_id: int) -> None:
        """Delete an event only when no confirmed bookings exist (BR-11)."""
        self.get_event(event_id)
        confirmed_count = self._event_repo.count_confirmed_bookings(event_id)
        ensure_event_can_be_deleted(confirmed_count)
        try:
            deleted = self._event_repo.delete(event_id)
            self._session.commit()
        except IntegrityError as exc:
            # Concurrent booking inserted after count_confirmed_bookings triggered FK RESTRICT.
            self._session.rollback()
            raise EventHasBookingsError(confirmed_count) from exc
        if not deleted:
            raise NotFoundError(f"Event {event_id} was not found.")

    def get_dashboard_stats(self) -> DashboardStats:
        """Return database-wide inventory and confirmed booking statistics."""
        return self._event_repo.get_dashboard_stats()
