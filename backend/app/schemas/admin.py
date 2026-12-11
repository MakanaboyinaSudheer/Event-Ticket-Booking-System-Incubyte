"""Pydantic response schemas for admin reporting endpoints."""

from __future__ import annotations

from pydantic import BaseModel, Field


class DashboardStatsResponse(BaseModel):
    """Database-wide event and booking summary returned to administrators."""

    total_events: int = Field(ge=0)
    total_capacity: int = Field(ge=0)
    total_booked: int = Field(ge=0)
    total_available: int = Field(ge=0)
