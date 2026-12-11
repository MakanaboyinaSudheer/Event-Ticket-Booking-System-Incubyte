"""Events API endpoints (FR-04 to FR-08)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.dependencies import AdminUserDep, ClockDep, SessionDep
from app.domain.records import EventCategory, EventRecord
from app.repositories.event_repository import EventRepository
from app.schemas.events import (
    EventResponse,
    EventStatusRequest,
    EventWriteRequest,
    PaginatedEventsResponse,
)
from app.schemas.ticket_types import TicketTypeResponse, TicketTypeWriteRequest
from app.services.event_service import EventService

router = APIRouter(prefix="/api/events", tags=["events"])


def _build_event_service(session: SessionDep, clock: ClockDep) -> EventService:
    return EventService(
        event_repo=EventRepository(session),
        session=session,
        clock=clock,
    )


EventServiceDep = Annotated[EventService, Depends(_build_event_service)]


def to_event_response(event: EventRecord) -> EventResponse:
    """Serialize an EventRecord domain object into an API EventResponse."""
    return EventResponse(
        id=event.id,
        event_code=event.event_code,
        name=event.name,
        venue=event.venue,
        category=event.category,
        starts_at=event.starts_at,
        price_cents=event.price_cents,
        total_seats=event.total_seats,
        seats_available=event.seats_available,
        status=event.status,
        created_at=event.created_at,
        updated_at=event.updated_at,
    )


def _normalize_query_dt(value: datetime | None) -> datetime | None:
    # Search filters accept naive datetimes as UTC; write payloads require explicit tzinfo.
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


@router.get("", response_model=PaginatedEventsResponse, status_code=status.HTTP_200_OK)
def list_events(
    service: EventServiceDep,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedEventsResponse:
    """List upcoming events with pagination."""
    items, total = service.list_upcoming(page=page, limit=limit)
    return PaginatedEventsResponse(
        items=[to_event_response(item) for item in items],
        page=page,
        limit=limit,
        total=total,
    )


# Declared before /{event_id} so "search" is never matched as an event ID.
@router.get("/search", response_model=PaginatedEventsResponse, status_code=status.HTTP_200_OK)
def search_events(
    service: EventServiceDep,
    name: Annotated[str | None, Query()] = None,
    venue: Annotated[str | None, Query()] = None,
    category: Annotated[EventCategory | None, Query()] = None,
    from_dt: Annotated[datetime | None, Query(alias="from")] = None,
    to_dt: Annotated[datetime | None, Query(alias="to")] = None,
    min_price: Annotated[int | None, Query(ge=0)] = None,
    max_price: Annotated[int | None, Query(ge=0)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PaginatedEventsResponse:
    """Search upcoming events by name, venue, category, date range, and price range."""
    items, total = service.search_events(
        name=name,
        venue=venue,
        category=category,
        from_dt=_normalize_query_dt(from_dt),
        to_dt=_normalize_query_dt(to_dt),
        min_price_cents=min_price,
        max_price_cents=max_price,
        page=page,
        limit=limit,
    )
    return PaginatedEventsResponse(
        items=[to_event_response(item) for item in items],
        page=page,
        limit=limit,
        total=total,
    )


@router.get("/{event_id}", response_model=EventResponse, status_code=status.HTTP_200_OK)
def get_event(event_id: int, service: EventServiceDep) -> EventResponse:
    """Return details for a single event."""
    return to_event_response(service.get_event(event_id))


@router.post("", response_model=EventResponse, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventWriteRequest,
    _admin: AdminUserDep,
    service: EventServiceDep,
) -> EventResponse:
    """Create a new event (Admin only)."""
    event = service.create_event(
        event_code=payload.event_code,
        name=payload.name,
        venue=payload.venue,
        category=payload.category,
        starts_at=payload.starts_at,
        price_cents=payload.price_cents,
        total_seats=payload.total_seats,
        status=payload.status,
    )
    return to_event_response(event)


@router.put("/{event_id}", response_model=EventResponse, status_code=status.HTTP_200_OK)
def update_event(
    event_id: int,
    payload: EventWriteRequest,
    _admin: AdminUserDep,
    service: EventServiceDep,
) -> EventResponse:
    """Update an existing event (Admin only)."""
    event = service.update_event(
        event_id,
        event_code=payload.event_code,
        name=payload.name,
        venue=payload.venue,
        category=payload.category,
        starts_at=payload.starts_at,
        price_cents=payload.price_cents,
        total_seats=payload.total_seats,
        status=payload.status,
    )
    return to_event_response(event)


@router.put("/{event_id}/status", response_model=EventResponse, status_code=status.HTTP_200_OK)
def update_event_status(
    event_id: int,
    payload: EventStatusRequest,
    _admin: AdminUserDep,
    service: EventServiceDep,
) -> EventResponse:
    """Apply a validated event lifecycle transition."""
    return to_event_response(service.transition_status(event_id, payload.status))


@router.get(
    "/{event_id}/ticket-types",
    response_model=list[TicketTypeResponse],
    status_code=status.HTTP_200_OK,
)
def list_ticket_types(
    event_id: int,
    service: EventServiceDep,
) -> list[TicketTypeResponse]:
    """List ticket categories for an event."""
    records = service.list_ticket_types(event_id)
    return [
        TicketTypeResponse(
            id=item.id,
            event_id=item.event_id,
            name=item.name,
            description=item.description,
            price_cents=item.price_cents,
            currency=item.currency,
            total_capacity=item.total_capacity,
            available_quantity=item.available_quantity,
            sales_starts_at=item.sales_starts_at,
            sales_ends_at=item.sales_ends_at,
            is_active=item.is_active,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
        for item in records
    ]


@router.post(
    "/{event_id}/ticket-types",
    response_model=TicketTypeResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_ticket_type(
    event_id: int,
    payload: TicketTypeWriteRequest,
    _admin: AdminUserDep,
    service: EventServiceDep,
) -> TicketTypeResponse:
    """Create an active or inactive ticket category for an event."""
    item = service.create_ticket_type(
        event_id=event_id,
        name=payload.name,
        description=payload.description,
        price_cents=payload.price_cents,
        currency=payload.currency,
        total_capacity=payload.total_capacity,
        sales_starts_at=payload.sales_starts_at,
        sales_ends_at=payload.sales_ends_at,
        is_active=payload.is_active,
    )
    return TicketTypeResponse(
        id=item.id,
        event_id=item.event_id,
        name=item.name,
        description=item.description,
        price_cents=item.price_cents,
        currency=item.currency,
        total_capacity=item.total_capacity,
        available_quantity=item.available_quantity,
        sales_starts_at=item.sales_starts_at,
        sales_ends_at=item.sales_ends_at,
        is_active=item.is_active,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_event(
    event_id: int,
    _admin: AdminUserDep,
    service: EventServiceDep,
) -> Response:
    """Delete an event without confirmed bookings (Admin only)."""
    service.delete_event(event_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
