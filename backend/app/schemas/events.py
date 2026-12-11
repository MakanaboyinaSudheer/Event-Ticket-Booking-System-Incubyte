"""Event request and response schemas (FR-04 to FR-08)."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field, field_validator

from app.domain.records import EventCategory, EventStatus


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must include timezone information (UTC).")
    return value.astimezone(UTC)


def _strip_non_empty(value: str, field_name: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be empty.")
    return cleaned


class EventWriteRequest(BaseModel):
    """Shared payload for creating or updating an event."""

    event_code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=200)
    venue: str = Field(min_length=1, max_length=200)
    category: EventCategory
    starts_at: datetime
    price_cents: int = Field(gt=0)
    total_seats: int = Field(ge=0)
    status: EventStatus = EventStatus.PUBLISHED

    @field_validator("event_code")
    @classmethod
    def _clean_code(cls, value: str) -> str:
        return _strip_non_empty(value, "event_code")

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _strip_non_empty(value, "name")

    @field_validator("venue")
    @classmethod
    def _clean_venue(cls, value: str) -> str:
        return _strip_non_empty(value, "venue")

    @field_validator("starts_at")
    @classmethod
    def _normalize_starts_at(cls, value: datetime) -> datetime:
        return _ensure_utc(value)


class EventResponse(BaseModel):
    """Event resource representation."""

    id: int
    event_code: str
    name: str
    venue: str
    category: EventCategory
    starts_at: datetime
    price_cents: int
    total_seats: int
    seats_available: int
    status: EventStatus
    created_at: datetime
    updated_at: datetime


class PaginatedEventsResponse(BaseModel):
    """Paginated list of events (document 2, section 2.5)."""

    items: list[EventResponse]
    page: int
    limit: int
    total: int


class EventStatusRequest(BaseModel):
    """Request for a controlled event lifecycle transition."""

    status: EventStatus
