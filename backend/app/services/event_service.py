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
from app.domain.events import ensure_event_can_be_deleted, transition_event_status
from app.domain.records import (
    DashboardStats,
    EventCategory,
    EventRecord,
    EventStatus,
    TicketTypeRecord,
)
from app.domain.seats import SeatInventory
from app.repositories.errors import DuplicateEventCodeError
from app.repositories.event_repository import EventRepository
from app.repositories.ticket_type_repository import TicketTypeRepository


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
        status: EventStatus = EventStatus.PUBLISHED,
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
                status=status,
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
        status: EventStatus = EventStatus.PUBLISHED,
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
                status=status,
            )
            self._session.commit()
        except DuplicateEventCodeError as exc:
            self._session.rollback()
            raise EventCodeExistsError("An event with this event code already exists.") from exc

        if updated is None:
            raise NotFoundError(f"Event {event_id} was not found.")
        return updated

    def transition_status(
        self,
        event_id: int,
        target_status: EventStatus,
    ) -> EventRecord:
        existing = self.get_event(event_id)
        current_status = existing.status
        try:
            next_status = transition_event_status(current_status, target_status)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        updated = self._event_repo.update(
            event_id,
            event_code=existing.event_code,
            name=existing.name,
            venue=existing.venue,
            category=existing.category,
            starts_at=existing.starts_at,
            price_cents=existing.price_cents,
            total_seats=existing.total_seats,
            seats_available=existing.seats_available,
            status=next_status,
        )
        self._session.commit()
        if updated is None:
            raise NotFoundError(f"Event {event_id} was not found.")
        return updated

    def list_ticket_types(self, event_id: int) -> list[TicketTypeRecord]:
        self.get_event(event_id)
        return TicketTypeRepository(self._session).list_for_event(event_id)

    def create_ticket_type(
        self,
        *,
        event_id: int,
        name: str,
        description: str | None,
        price_cents: int,
        currency: str,
        total_capacity: int,
        sales_starts_at: datetime | None,
        sales_ends_at: datetime | None,
        is_active: bool,
    ) -> TicketTypeRecord:
        self.get_event(event_id)
        if (
            sales_starts_at is not None
            and sales_ends_at is not None
            and sales_starts_at >= sales_ends_at
        ):
            raise ValidationError("Sales start time must be before sales end time.")
        ticket_type = TicketTypeRepository(self._session).create(
            event_id=event_id,
            name=name,
            description=description,
            price_cents=price_cents,
            currency=currency,
            total_capacity=total_capacity,
            sales_starts_at=sales_starts_at,
            sales_ends_at=sales_ends_at,
            is_active=is_active,
        )
        self._session.commit()
        return ticket_type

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
