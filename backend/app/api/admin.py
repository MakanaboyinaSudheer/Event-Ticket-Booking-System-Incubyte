"""Administrator reporting endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import AdminUserDep, ClockDep, SessionDep
from app.repositories.event_repository import EventRepository
from app.schemas.admin import DashboardStatsResponse
from app.services.event_service import EventService

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _build_event_service(session: SessionDep, clock: ClockDep) -> EventService:
    return EventService(
        event_repo=EventRepository(session),
        session=session,
        clock=clock,
    )


EventServiceDep = Annotated[EventService, Depends(_build_event_service)]


@router.get("/dashboard/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    _admin: AdminUserDep,
    event_service: EventServiceDep,
) -> DashboardStatsResponse:
    """Return aggregate capacity and booking statistics across all events."""
    stats = event_service.get_dashboard_stats()
    return DashboardStatsResponse(
        total_events=stats.total_events,
        total_capacity=stats.total_capacity,
        total_booked=stats.total_booked,
        total_available=stats.total_available,
    )
