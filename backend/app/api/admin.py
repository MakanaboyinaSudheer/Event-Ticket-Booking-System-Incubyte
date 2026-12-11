"""Administrator reporting endpoints."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from app.api.dependencies import AdminUserDep, ClockDep, SessionDep
from app.api.events import EventServiceDep
from app.models.booking import BookingModel
from app.models.ticketing import IssuedTicketModel, PaymentModel, RefundModel
from app.models.user import UserModel
from app.schemas.admin import DashboardStatsResponse
from app.services.notification_service import NotificationService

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


@router.get("/ticketing/stats")
def get_ticketing_stats(
    _admin: AdminUserDep,
    session: SessionDep,
) -> dict[str, int]:
    """Return payment, refund and ticket inventory aggregate counts."""
    payment_count = int(session.scalar(select(func.count()).select_from(PaymentModel)) or 0)
    refund_count = int(session.scalar(select(func.count()).select_from(RefundModel)) or 0)
    ticket_count = int(session.scalar(select(func.count()).select_from(IssuedTicketModel)) or 0)
    checked_in = int(
        session.scalar(
            select(func.count())
            .select_from(IssuedTicketModel)
            .where(IssuedTicketModel.checked_in_at.is_not(None))
        )
        or 0
    )
    return {
        "payments": payment_count,
        "refunds": refund_count,
        "tickets": ticket_count,
        "checked_in": checked_in,
    }


@router.post("/notifications/process")
def process_notifications(
    _admin: AdminUserDep,
    session: SessionDep,
    clock: ClockDep,
) -> dict[str, object]:
    """Development-safe processor boundary for the notification outbox."""
    return {
        "processed": NotificationService(session=session, clock=clock).process_pending(),
        "provider_configured": False,
        "note": (
            "Pending notifications remain unprocessed until a verified "
            "provider adapter is configured."
        ),
    }


@router.get("/bookings")
def list_admin_bookings(
    _admin: AdminUserDep,
    session: SessionDep,
) -> list[dict[str, object]]:
    rows = session.scalars(
        select(BookingModel).order_by(BookingModel.booked_at.desc()).limit(200)
    ).all()
    return [
        {
            "id": row.id,
            "booking_reference": row.booking_reference,
            "user_id": row.user_id,
            "event_id": row.event_id,
            "tickets": row.tickets,
            "total_cents": row.total_cents,
            "status": row.status.value,
            "booked_at": row.booked_at,
            "cancelled_at": row.cancelled_at,
        }
        for row in rows
    ]


@router.get("/payments")
def list_admin_payments(
    _admin: AdminUserDep,
    session: SessionDep,
) -> list[dict[str, object]]:
    rows = session.scalars(
        select(PaymentModel).order_by(PaymentModel.created_at.desc()).limit(200)
    ).all()
    return [
        {
            "id": row.id,
            "booking_id": row.booking_id,
            "provider": row.provider,
            "provider_order_id": row.provider_order_id,
            "provider_payment_id": row.provider_payment_id,
            "amount_cents": row.amount_cents,
            "currency": row.currency,
            "status": row.status.value,
        }
        for row in rows
    ]


@router.get("/refunds")
def list_admin_refunds(
    _admin: AdminUserDep,
    session: SessionDep,
) -> list[dict[str, object]]:
    rows = session.scalars(
        select(RefundModel).order_by(RefundModel.created_at.desc()).limit(200)
    ).all()
    return [
        {
            "id": row.id,
            "payment_id": row.payment_id,
            "amount_cents": row.amount_cents,
            "provider_refund_id": row.provider_refund_id,
            "status": row.status.value,
        }
        for row in rows
    ]


@router.get("/events/{event_id}/attendees.csv")
def export_event_attendees(
    event_id: int,
    _admin: AdminUserDep,
    session: SessionDep,
) -> StreamingResponse:
    rows = session.execute(
        select(
            IssuedTicketModel.public_id,
            IssuedTicketModel.ticket_type_name,
            IssuedTicketModel.status,
            IssuedTicketModel.checked_in_at,
            BookingModel.booking_reference,
            UserModel.name,
            UserModel.email,
        )
        .join(BookingModel, BookingModel.id == IssuedTicketModel.booking_id)
        .join(UserModel, UserModel.id == BookingModel.user_id)
        .where(IssuedTicketModel.event_id == event_id)
        .order_by(IssuedTicketModel.id.asc())
    ).all()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "ticket_reference",
            "ticket_type",
            "status",
            "checked_in_at",
            "booking_reference",
            "name",
            "email",
        ]
    )
    for row in rows:
        writer.writerow(
            [
                row.public_id,
                row.ticket_type_name,
                row.status.value,
                row.checked_in_at.isoformat() if row.checked_in_at else "",
                row.booking_reference or "",
                row.name,
                row.email,
            ]
        )
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="event-{event_id}-attendees.csv"'},
    )
