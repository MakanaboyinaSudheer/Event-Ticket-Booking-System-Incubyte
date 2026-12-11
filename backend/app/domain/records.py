"""Domain entities and enums shared across services and repositories.

Contains pure Python dataclasses and enums with zero framework or ORM imports.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class UserRole(StrEnum):
    """Supported user roles."""

    USER = "user"
    ADMIN = "admin"


class EventCategory(StrEnum):
    """Supported event categories."""

    CONCERT = "concert"
    CONFERENCE = "conference"
    SPORTS = "sports"
    THEATRE = "theatre"


class EventStatus(StrEnum):
    """Controlled event lifecycle states."""

    DRAFT = "draft"
    PUBLISHED = "published"
    BOOKING_OPEN = "booking_open"
    BOOKING_CLOSED = "booking_closed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    ARCHIVED = "archived"


@dataclass(frozen=True, slots=True)
class UserRecord:
    """User account as seen by the domain and service layers."""

    id: int
    name: str
    email: str
    password_hash: str
    role: UserRole
    created_at: datetime


@dataclass(frozen=True, slots=True)
class EventRecord:
    """Event as seen by the domain and service layers."""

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


@dataclass(frozen=True, slots=True)
class DashboardStats:
    """Aggregate inventory and booking metrics across all persisted events."""

    total_events: int
    total_capacity: int
    total_booked: int
    total_available: int


@dataclass(frozen=True, slots=True)
class TicketTypeRecord:
    """Ticket category and inventory as seen by domain services."""

    id: int
    event_id: int
    name: str
    description: str | None
    price_cents: int
    currency: str
    total_capacity: int
    available_quantity: int
    sales_starts_at: datetime | None
    sales_ends_at: datetime | None
    is_active: bool
    created_at: datetime
    updated_at: datetime
