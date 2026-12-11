"""Booking, seat addition, and cancellation use cases (FR-09 to FR-12, BR-02 to BR-10, NFR-01)."""

from __future__ import annotations

import contextlib
import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.bookings import (
    BookingRecord,
    BookingStatus,
    cancel_booking,
    price_booking,
    validate_ticket_count,
)
from app.domain.clock import Clock
from app.domain.errors import (
    IdempotencyConflictError,
    InvalidTicketCountError,
    NotFoundError,
    SeatInvariantError,
    SeatsInsufficientError,
    ValidationError,
)
from app.domain.events import ensure_event_is_bookable
from app.domain.records import EventRecord
from app.domain.seats import SeatInventory
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository

IDEMPOTENCY_TTL_SECONDS = 86_400


@dataclass(frozen=True, slots=True)
class BookingWithEvent:
    """Booking paired with its associated event snapshot for user history views."""

    booking: BookingRecord
    event: EventRecord | None


def _request_fingerprint(event_id: int, tickets: int) -> str:
    raw = f"{event_id}:{tickets}".encode()
    return hashlib.sha256(raw).hexdigest()


def _serialize_booking(booking: BookingRecord, request_hash: str) -> str:
    payload = {
        "request_hash": request_hash,
        "booking": {
            "id": booking.id,
            "user_id": booking.user_id,
            "event_id": booking.event_id,
            "tickets": booking.tickets,
            "unit_price_cents": booking.unit_price_cents,
            "total_cents": booking.total_cents,
            "status": booking.status.value,
            "booked_at": booking.booked_at.isoformat(),
            "cancelled_at": booking.cancelled_at.isoformat() if booking.cancelled_at else None,
        },
    }
    return json.dumps(payload)


def _deserialize_booking(raw: str) -> tuple[str, BookingRecord]:
    data = json.loads(raw)
    b = data["booking"]
    record = BookingRecord(
        id=int(b["id"]),
        user_id=int(b["user_id"]),
        event_id=int(b["event_id"]),
        tickets=int(b["tickets"]),
        unit_price_cents=int(b["unit_price_cents"]),
        total_cents=int(b["total_cents"]),
        status=BookingStatus(b["status"]),
        booked_at=datetime.fromisoformat(b["booked_at"]),
        cancelled_at=(datetime.fromisoformat(b["cancelled_at"]) if b["cancelled_at"] else None),
    )
    return str(data["request_hash"]), record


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
    ) -> None:
        self._event_repo = event_repo
        self._booking_repo = booking_repo
        self._session = session
        self._clock = clock
        self._redis = redis_client

    def _require_valid_ticket_number(self, tickets: object) -> int:
        if isinstance(tickets, bool) or not isinstance(tickets, int) or tickets < 1:
            raise InvalidTicketCountError("Ticket count must be a whole number of at least 1.")
        return tickets

    def _check_idempotency(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: int,
        idempotency_key: str,
    ) -> BookingRecord | None:
        req_hash = _request_fingerprint(event_id, tickets)
        redis_key = f"idempotency:book:{user_id}:{idempotency_key}"

        if self._redis is not None:
            try:
                cached = self._redis.get(redis_key)
                if cached is not None:
                    stored_hash, stored_booking = _deserialize_booking(str(cached))
                    if stored_hash != req_hash:
                        raise IdempotencyConflictError(
                            "Idempotency-Key was already used with different request parameters."
                        )
                    return stored_booking
            except RedisError:
                pass

        existing = self._booking_repo.get_by_idempotency_key(
            user_id=user_id,
            idempotency_key=idempotency_key,
        )
        if existing is not None:
            if existing.event_id != event_id or existing.tickets != tickets:
                raise IdempotencyConflictError(
                    "Idempotency-Key was already used with different request parameters."
                )
            return existing
        return None

    def _store_idempotency(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: int,
        idempotency_key: str,
        booking: BookingRecord,
    ) -> None:
        if self._redis is None:
            return
        req_hash = _request_fingerprint(event_id, tickets)
        redis_key = f"idempotency:book:{user_id}:{idempotency_key}"
        with contextlib.suppress(RedisError):
            self._redis.setex(
                redis_key,
                IDEMPOTENCY_TTL_SECONDS,
                _serialize_booking(booking, req_hash),
            )

    def book_tickets(
        self,
        *,
        user_id: int,
        event_id: int,
        tickets: object,
        idempotency_key: str | None = None,
    ) -> BookingRecord:
        """Reserve tickets atomically inside a transaction (ADR-004, BR-02, BR-03, BR-04)."""
        ticket_count = self._require_valid_ticket_number(tickets)

        clean_key: str | None = None
        if idempotency_key is not None and idempotency_key.strip():
            clean_key = idempotency_key.strip()
            if len(clean_key) > 64:
                raise ValidationError(
                    "Idempotency-Key must not exceed 64 characters.",
                    details={"field": "Idempotency-Key"},
                )
            cached_booking = self._check_idempotency(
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
        ensure_event_is_bookable(event.starts_at, self._clock)
        validate_ticket_count(ticket_count, event.seats_available)
        pricing = price_booking(event.price_cents, ticket_count)

        reserved = self._event_repo.reserve_seats_atomic(
            event_id=event_id,
            tickets=ticket_count,
            now=now,
        )
        if not reserved:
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
            self._session.rollback()
            if clean_key is not None:
                existing = self._booking_repo.get_by_idempotency_key(
                    user_id=user_id,
                    idempotency_key=clean_key,
                )
                if existing is not None:
                    if existing.event_id != event_id or existing.tickets != ticket_count:
                        raise IdempotencyConflictError(
                            "Idempotency-Key was already used with different request parameters."
                        ) from exc
                    return existing
            raise exc

        if clean_key is not None:
            self._store_idempotency(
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
        bookings, total = self._booking_repo.list_by_user(user_id=user_id, page=page, limit=limit)
        event_cache: dict[int, EventRecord | None] = {}
        enriched: list[BookingWithEvent] = []
        for booking in bookings:
            if booking.event_id not in event_cache:
                event_cache[booking.event_id] = self._event_repo.get_by_id(booking.event_id)
            enriched.append(BookingWithEvent(booking=booking, event=event_cache[booking.event_id]))
        return enriched, total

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

        self._session.commit()
        return updated
