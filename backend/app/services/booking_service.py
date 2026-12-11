"""Booking, seat addition, and cancellation use cases (FR-09 to FR-12, BR-02 to BR-10, NFR-01)."""

from __future__ import annotations

from dataclasses import dataclass, replace

from redis import Redis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.bookings import (
    BookingRecord,
    BookingStatus,
    cancel_booking,
    price_booking,
    require_ticket_quantity,
    validate_ticket_count,
)
from app.domain.clock import Clock
from app.domain.errors import (
    NotFoundError,
    SeatInvariantError,
    SeatsInsufficientError,
    ValidationError,
)
from app.domain.events import ensure_event_is_bookable, ensure_event_state_can_book
from app.domain.records import EventRecord
from app.domain.seats import SeatInventory
from app.models.booking import BookingModel
from app.models.ticketing import (
    IssuedTicketModel,
    IssuedTicketStatus,
    PaymentModel,
    PaymentStatus,
    RefundModel,
    RefundStatus,
)
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository
from app.services.idempotency import IdempotencyCoordinator


@dataclass(frozen=True, slots=True)
class BookingWithEvent:
    """Booking paired with its associated event snapshot for user history views."""

    booking: BookingRecord
    event: EventRecord | None


class BookingService:
    """Coordinates ticket booking, seat additions, listing, and cancellation."""

    def __init__(
        self,
        *,
        event_repo: EventRepository,
        booking_repo: BookingRepository,
        session: Session,
        clock: Clock,
        redis_client: Redis | None = None,
        idempotency: IdempotencyCoordinator | None = None,
    ) -> None:
        self._event_repo = event_repo
        self._booking_repo = booking_repo
        self._session = session
        self._clock = clock
        self._idempotency = idempotency or IdempotencyCoordinator(
            booking_repo=booking_repo,
            redis_client=redis_client,
        )

    def _clean_idempotency_key(self, raw_key: str | None) -> str | None:
        if raw_key is None or not raw_key.strip():
            return None
        cleaned = raw_key.strip()
        if len(cleaned) > 64:
            raise ValidationError(
                "Idempotency-Key must not exceed 64 characters.",
                details={"field": "Idempotency-Key"},
            )
        return cleaned

    def book_tickets(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: object,
        idempotency_key: str | None = None,
    ) -> BookingRecord:
        """Reserve tickets atomically inside a transaction (ADR-004, BR-02, BR-03, BR-04)."""
        ticket_count = require_ticket_quantity(tickets)
        clean_key = self._clean_idempotency_key(idempotency_key)

        if clean_key is not None:
            cached_booking = self._idempotency.check(
                user_id=user_id,
                event_id=event_id,
                tickets=ticket_count,
                idempotency_key=clean_key,
            )
            if cached_booking is not None:
                return cached_booking

        event = self._event_repo.get_by_id(event_id)
        if event is None:
            raise NotFoundError(f"Event {event_id} was not found.")

        now = self._clock.now()
        ensure_event_state_can_book(event.status)
        ensure_event_is_bookable(event.starts_at, self._clock)
        validate_ticket_count(ticket_count, event.seats_available)
        pricing = price_booking(event.price_cents, ticket_count)

        reserved = self._event_repo.reserve_seats_atomic(
            event_id=event_id,
            tickets=ticket_count,
            now=now,
        )
        if not reserved:
            # Roll back so the re-read sees the latest committed seats/start time from a racing txn.
            self._session.rollback()
            latest = self._event_repo.get_by_id(event_id)
            if latest is None:
                raise NotFoundError(f"Event {event_id} was not found.")
            ensure_event_is_bookable(latest.starts_at, self._clock)
            raise SeatsInsufficientError(requested=ticket_count, available=latest.seats_available)

        try:
            booking = self._booking_repo.create(
                user_id=user_id,
                event_id=event_id,
                tickets=ticket_count,
                unit_price_cents=pricing.unit_price_cents,
                total_cents=pricing.total_cents,
                booked_at=now,
                idempotency_key=clean_key,
            )
            self._session.commit()
        except IntegrityError as exc:
            # Rollback reverts the uncommitted seat deduction before checking idempotency.
            self._session.rollback()
            if clean_key is not None:
                existing = self._idempotency.resolve_unique_violation(
                    user_id=user_id,
                    event_id=event_id,
                    tickets=ticket_count,
                    idempotency_key=clean_key,
                )
                if existing is not None:
                    return existing
            raise exc

        if clean_key is not None:
            self._idempotency.store(
                user_id=user_id,
                event_id=event_id,
                tickets=ticket_count,
                idempotency_key=clean_key,
                booking=booking,
            )
        return booking

    def add_seats(self, *, event_id: int, seats: int) -> EventRecord:
        """Increase an event's total and available seats (FR-10, Admin only)."""
        existing = self._event_repo.get_by_id(event_id)
        if existing is None:
            raise NotFoundError(f"Event {event_id} was not found.")

        inventory = SeatInventory(
            total_seats=existing.total_seats,
            seats_available=existing.seats_available,
        )
        inventory.add_seats(seats)

        updated = self._event_repo.add_seats(event_id, seats)
        self._session.commit()
        if updated is None:
            raise NotFoundError(f"Event {event_id} was not found.")
        return updated

    def list_my_bookings(
        self,
        *,
        user_id: int,
        page: int = 1,
        limit: int = 20,
    ) -> tuple[list[BookingWithEvent], int]:
        """List bookings belonging only to the authenticated user (FR-11)."""
        joined_rows, total = self._booking_repo.list_by_user_with_events(
            user_id=user_id,
            page=page,
            limit=limit,
        )
        return (
            [BookingWithEvent(booking=booking, event=event) for booking, event in joined_rows],
            total,
        )

    def cancel_user_booking(self, *, booking_id: int, requester_id: int) -> BookingRecord:
        """Cancel a booking under BR-05 to BR-08 and atomically restore seats."""
        booking = self._booking_repo.get_by_id_for_update(booking_id)
        if booking is None:
            self._session.rollback()
            raise NotFoundError(f"Booking {booking_id} was not found.")

        event = self._event_repo.get_by_id(booking.event_id)
        if event is None:
            self._session.rollback()
            raise NotFoundError(f"Event {booking.event_id} was not found.")

        result = cancel_booking(
            booking=booking,
            requester_id=requester_id,
            event_starts_at=event.starts_at,
            clock=self._clock,
        )
        assert result.booking.cancelled_at is not None

        updated = self._booking_repo.mark_cancelled(
            booking.id,
            cancelled_at=result.booking.cancelled_at,
        )
        if updated is None:
            self._session.rollback()
            raise NotFoundError(f"Booking {booking_id} was not found.")

        released = self._event_repo.release_seats_atomic(
            event_id=booking.event_id,
            tickets=result.seats_returned,
        )
        if not released:
            self._session.rollback()
            raise SeatInvariantError("Releasing these seats would exceed total capacity.")

        succeeded_payment = self._session.scalars(
            select(PaymentModel).where(
                PaymentModel.booking_id == booking.id,
                PaymentModel.status == PaymentStatus.SUCCEEDED,
            )
        ).first()
        if succeeded_payment is not None:
            refund = RefundModel(
                payment_id=succeeded_payment.id,
                amount_cents=succeeded_payment.amount_cents,
                status=RefundStatus.PENDING,
            )
            succeeded_payment.status = PaymentStatus.REFUND_PENDING
            booking_model = self._session.get(BookingModel, booking.id)
            if booking_model is not None:
                booking_model.status = BookingStatus.REFUND_PENDING
            updated = replace(updated, status=BookingStatus.REFUND_PENDING)
            for ticket in self._session.scalars(
                select(IssuedTicketModel).where(IssuedTicketModel.booking_id == booking.id)
            ).all():
                ticket.status = IssuedTicketStatus.REFUNDED
            self._session.add(refund)

        self._session.commit()
        return updated
