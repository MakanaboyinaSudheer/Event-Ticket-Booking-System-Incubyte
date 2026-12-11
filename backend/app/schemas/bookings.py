"""Booking request and response schemas (FR-09 to FR-12)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, StrictInt

from app.domain.bookings import BookingStatus
from app.domain.records import EventCategory


class BookTicketsRequest(BaseModel):
    """Payload for booking tickets for an event."""

    # Typed as Any intentionally so non-int / bool / <=0 inputs reach BookingService
    # and raise InvalidTicketCountError (INVALID_TICKET_COUNT) instead of VALIDATION_ERROR.
    tickets: Any


class AddSeatsRequest(BaseModel):
    """Payload for adding seat capacity to an event (Admin only)."""

    seats: StrictInt = Field(ge=1)


class BookingEventSummary(BaseModel):
    """Lightweight event summary embedded in user booking listings."""

    id: int
    event_code: str
    name: str
    venue: str
    category: EventCategory
    starts_at: datetime


class BookingResponse(BaseModel):
    """Booking resource representation."""

    id: int
    user_id: int
    event_id: int
    tickets: int
    unit_price_cents: int
    total_cents: int
    status: BookingStatus
    booked_at: datetime
    cancelled_at: datetime | None
    booking_reference: str | None = None
    expires_at: datetime | None = None
    event: BookingEventSummary | None = None


class PaginatedBookingsResponse(BaseModel):
    """Paginated list of a user's bookings."""

    items: list[BookingResponse]
    page: int
    limit: int
    total: int
