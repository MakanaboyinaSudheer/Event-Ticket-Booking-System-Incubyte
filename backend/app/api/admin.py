"""Administrator reporting endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import AdminUserDep
from app.api.events import EventServiceDep
from app.schemas.admin import DashboardStatsResponse

router = APIRouter(prefix="/api/admin", tags=["admin"])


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
