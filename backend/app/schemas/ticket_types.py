"""Ticket type request and response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class TicketTypeWriteRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    price_cents: int = Field(gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)
    total_capacity: int = Field(ge=0)
    sales_starts_at: datetime | None = None
    sales_ends_at: datetime | None = None
    is_active: bool = True

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name must not be empty.")
        return cleaned

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        cleaned = value.strip().upper()
        if len(cleaned) != 3:
            raise ValueError("Currency must be a three-letter code.")
        return cleaned


class TicketTypeResponse(BaseModel):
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
