"""Bookings and seat capacity API endpoints (FR-09 to FR-12)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, status
from redis import Redis

from app.api.dependencies import (
    AdminUserDep,
    ClockDep,
    CurrentUserDep,
    RedisDep,
    SessionDep,
)
from app.api.events import to_event_response
from app.domain.bookings import BookingRecord
from app.domain.records import EventRecord
from app.repositories.booking_repository import BookingRepository
from app.repositories.event_repository import EventRepository
from app.schemas.bookings import (
    AddSeatsRequest,
    BookingEventSummary,
    BookingResponse,
    BookTicketsRequest,
    PaginatedBookingsResponse,
)
from app.schemas.events import EventResponse
from app.services.booking_service import BookingService

router = APIRouter(prefix="/api", tags=["bookings"])


def _build_booking_service(
    session: SessionDep,
    clock: ClockDep,
    redis_client: RedisDep,
) -> BookingService:
    return BookingService(
        event_repo=EventRepository(session),
        booking_repo=BookingRepository(session),
        session=session,
        clock=clock,
        redis_client=redis_client if isinstance(redis_client, Redis) else None,
    )


BookingServiceDep = Annotated[BookingService, Depends(_build_booking_service)]


def _to_booking_response(
    booking: BookingRecord,
    event: EventRecord | None = None,
) -> BookingResponse:
    """Serialize a booking, embedding an event summary for history listings."""
    summary = (
        BookingEventSummary(
            id=event.id,
            event_code=event.event_code,
            name=event.name,
            venue=event.venue,
            category=event.category,
            starts_at=event.starts_at,
        )
        if event is not None
        else None
    )
    return BookingResponse(
        id=booking.id,
        user_id=booking.user_id,
        event_id=booking.event_id,
        tickets=booking.tickets,
        unit_price_cents=booking.unit_price_cents,
        total_cents=booking.total_cents,
        status=booking.status,
        booked_at=booking.booked_at,
        cancelled_at=booking.cancelled_at,
        booking_reference=booking.booking_reference,
        expires_at=booking.expires_at,
        event=summary,
    )


@router.post(
    "/events/{event_id}/book",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
)
def book_tickets(
    event_id: int,
    payload: BookTicketsRequest,
    current_user: CurrentUserDep,
    service: BookingServiceDep,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> BookingResponse:
    """Book one or more tickets for an upcoming event."""
    booking = service.book_tickets(
        user_id=current_user.id,
        event_id=event_id,
        tickets=payload.tickets,
        idempotency_key=idempotency_key,
    )
    return _to_booking_response(booking)


@router.post(
    "/events/{event_id}/add-seats",
    response_model=EventResponse,
    status_code=status.HTTP_200_OK,
)
def add_seats(
    event_id: int,
    payload: AddSeatsRequest,
    _admin: AdminUserDep,
    service: BookingServiceDep,
) -> EventResponse:
    """Increase total and available seats for an event (Admin only)."""
    event = service.add_seats(event_id=event_id, seats=payload.seats)
    return to_event_response(event)


@router.get(
    "/bookings/me",
    response_model=PaginatedBookingsResponse,
    status_code=status.HTTP_200_OK,
)
def list_my_bookings(
    current_user: CurrentUserDep,
    service: BookingServiceDep,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedBookingsResponse:
    """List bookings created by the authenticated user."""
    rows, total = service.list_my_bookings(user_id=current_user.id, page=page, limit=limit)
    return PaginatedBookingsResponse(
        items=[_to_booking_response(row.booking, row.event) for row in rows],
        page=page,
        limit=limit,
        total=total,
    )


@router.post(
    "/bookings/{booking_id}/cancel",
    response_model=BookingResponse,
    status_code=status.HTTP_200_OK,
)
def cancel_booking_endpoint(
    booking_id: int,
    current_user: CurrentUserDep,
    service: BookingServiceDep,
) -> BookingResponse:
    """Cancel a confirmed booking before the event starts."""
    booking = service.cancel_user_booking(
        booking_id=booking_id,
        requester_id=current_user.id,
    )
    return _to_booking_response(booking)
