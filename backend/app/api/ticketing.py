"""Reservation, test payment, issued ticket and check-in API routes."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import AdminUserDep, ClockDep, CurrentUserDep, SessionDep, SettingsDep
from app.domain.errors import ForbiddenError, NotFoundError, ValidationError
from app.payments.razorpay import PaymentProviderError, RazorpayAdapter
from app.schemas.ticketing import (
    CheckInRequest,
    CreateHoldRequest,
    IssuedTicketResponse,
    PaymentOrderRequest,
    PaymentOrderResponse,
    RazorpayOrderRequest,
    RazorpayOrderResponse,
    RazorpayVerifyRequest,
    ReservationHoldResponse,
    TestPaymentConfirmRequest,
)
from app.services.ticketing_service import TicketingService

router = APIRouter(prefix="/api", tags=["ticketing"])


def _build_service(session: SessionDep, clock: ClockDep) -> TicketingService:
    return TicketingService(session=session, clock=clock)


TicketingServiceDep = Annotated[TicketingService, Depends(_build_service)]


def _hold_response(hold: object) -> ReservationHoldResponse:
    return ReservationHoldResponse(
        public_id=hold.public_id,
        event_id=hold.event_id,
        ticket_type_id=hold.ticket_type_id,
        quantity=hold.quantity,
        status=hold.status.value,
        expires_at=hold.expires_at,
    )


@router.post("/reservations", response_model=ReservationHoldResponse)
def create_reservation(
    payload: CreateHoldRequest,
    current_user: CurrentUserDep,
    service: TicketingServiceDep,
) -> ReservationHoldResponse:
    return _hold_response(
        service.create_hold(
            user_id=current_user.id,
            event_id=payload.event_id,
            ticket_type_id=payload.ticket_type_id,
            quantity=payload.quantity,
            ttl_seconds=payload.ttl_seconds,
        )
    )


@router.post("/reservations/{hold_public_id}/release", response_model=ReservationHoldResponse)
def release_reservation(
    hold_public_id: str,
    current_user: CurrentUserDep,
    service: TicketingServiceDep,
) -> ReservationHoldResponse:
    return _hold_response(
        service.release_hold(
            hold_public_id=hold_public_id,
            user_id=current_user.id,
        )
    )


@router.post("/reservations/expire", status_code=200)
def expire_reservations(
    _admin: AdminUserDep,
    service: TicketingServiceDep,
) -> dict[str, int]:
    """Repeatable MySQL-authoritative expiry sweep for operators and scheduled jobs."""
    return {"expired": service.expire_holds()}


@router.post("/payments/test/order", response_model=PaymentOrderResponse)
def create_test_payment_order(
    payload: PaymentOrderRequest,
    current_user: CurrentUserDep,
    settings: SettingsDep,
    service: TicketingServiceDep,
) -> PaymentOrderResponse:
    payment = service.create_test_payment(
        hold_public_id=payload.hold_public_id,
        user_id=current_user.id,
        app_env=settings.app_env,
    )
    return PaymentOrderResponse(
        payment_id=payment.id,
        provider=payment.provider,
        provider_order_id=payment.provider_order_id or "",
        amount_cents=payment.amount_cents,
        currency=payment.currency,
        status=payment.status.value,
    )


@router.post("/payments/test/confirm")
def confirm_test_payment(
    payload: TestPaymentConfirmRequest,
    current_user: CurrentUserDep,
    settings: SettingsDep,
    service: TicketingServiceDep,
) -> dict[str, object]:
    booking, tickets = service.confirm_test_payment(
        hold_public_id=payload.hold_public_id,
        provider_payment_id=payload.provider_payment_id,
        user_id=current_user.id,
        app_env=settings.app_env,
    )
    return {
        "booking_id": booking.id,
        "booking_reference": booking.booking_reference,
        "tickets": [
            {
                "public_id": ticket.public_id,
                "event_id": ticket.event_id,
                "ticket_type_name": ticket.ticket_type_name,
                "status": ticket.status.value,
            }
            for ticket in tickets
        ],
    }


def _razorpay_adapter(settings: SettingsDep) -> RazorpayAdapter:
    if not settings.razorpay_key_id or not settings.razorpay_key_secret:
        raise PaymentProviderError("Razorpay credentials are not configured.")
    return RazorpayAdapter(
        key_id=settings.razorpay_key_id,
        key_secret=settings.razorpay_key_secret,
        webhook_secret=settings.razorpay_webhook_secret or "",
    )


@router.post("/payments/razorpay/order", response_model=RazorpayOrderResponse)
def create_razorpay_order(
    payload: RazorpayOrderRequest,
    current_user: CurrentUserDep,
    settings: SettingsDep,
    service: TicketingServiceDep,
) -> RazorpayOrderResponse:
    try:
        payment, order = service.create_razorpay_order(
            hold_public_id=payload.hold_public_id,
            user_id=current_user.id,
            adapter=_razorpay_adapter(settings),
        )
    except PaymentProviderError as exc:
        raise ValidationError(str(exc)) from exc
    return RazorpayOrderResponse(
        provider_order_id=payment.provider_order_id or order.order_id,
        amount_cents=order.amount_cents,
        currency=order.currency,
        key_id=order.key_id,
    )


@router.post("/payments/razorpay/verify")
def verify_razorpay_payment(
    payload: RazorpayVerifyRequest,
    current_user: CurrentUserDep,
    settings: SettingsDep,
    service: TicketingServiceDep,
) -> dict[str, object]:
    try:
        adapter = _razorpay_adapter(settings)
    except PaymentProviderError as exc:
        raise ValidationError(str(exc)) from exc
    if not adapter.verify_checkout(
        razorpay_order_id=payload.razorpay_order_id,
        razorpay_payment_id=payload.razorpay_payment_id,
        razorpay_signature=payload.razorpay_signature,
    ):
        raise ValidationError("Razorpay payment signature is invalid.")
    booking, tickets = service.confirm_provider_payment(
        provider_order_id=payload.razorpay_order_id,
        provider_payment_id=payload.razorpay_payment_id,
        user_id=current_user.id,
    )
    return {
        "booking_id": booking.id,
        "booking_reference": booking.booking_reference,
        "tickets": [ticket.public_id for ticket in tickets],
    }


@router.post("/payments/razorpay/webhook", status_code=200)
async def razorpay_webhook(
    request: Request,
    settings: SettingsDep,
    service: TicketingServiceDep,
) -> dict[str, str]:
    raw_body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")
    try:
        adapter = _razorpay_adapter(settings)
    except PaymentProviderError as exc:
        raise ForbiddenError(str(exc)) from exc
    if not adapter.verify_webhook(raw_body=raw_body, signature=signature):
        raise ForbiddenError("Razorpay webhook signature is invalid.")

    payload = json.loads(raw_body.decode("utf-8"))
    event = payload.get("event")
    entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
    refund_entity = payload.get("payload", {}).get("refund", {}).get("entity", {})
    if event == "refund.processed" or event == "refund.failed":
        provider_refund_id = refund_entity.get("id")
        provider_payment_id = refund_entity.get("payment_id")
        if isinstance(provider_refund_id, str) and isinstance(provider_payment_id, str):
            service.reconcile_refund(
                provider_refund_id=provider_refund_id,
                provider_payment_id=provider_payment_id,
                succeeded=event == "refund.processed",
            )
        return {"status": "processed"}
    order_id = entity.get("order_id")
    payment_id = entity.get("id")
    if event == "payment.failed" and isinstance(order_id, str):
        service.mark_payment_failed(provider_order_id=order_id)
        return {"status": "processed"}
    if (
        event != "payment.captured"
        or not isinstance(order_id, str)
        or not isinstance(payment_id, str)
    ):
        return {"status": "ignored"}

    try:
        service.confirm_webhook_payment(
            provider_order_id=order_id,
            provider_payment_id=payment_id,
        )
    except NotFoundError as exc:
        raise ForbiddenError(str(exc)) from exc
    return {"status": "processed"}


@router.get("/bookings/{booking_id}/tickets", response_model=list[IssuedTicketResponse])
def list_booking_tickets(
    booking_id: int,
    current_user: CurrentUserDep,
    service: TicketingServiceDep,
) -> list[IssuedTicketResponse]:
    tickets = service.list_tickets_for_booking(
        booking_id=booking_id,
        user_id=current_user.id,
    )
    return [
        IssuedTicketResponse(
            public_id=ticket.public_id,
            booking_id=ticket.booking_id,
            event_id=ticket.event_id,
            ticket_type_name=ticket.ticket_type_name,
            status=ticket.status.value,
            issued_at=ticket.issued_at,
            checked_in_at=ticket.checked_in_at,
        )
        for ticket in tickets
    ]


@router.post("/check-in")
def check_in_ticket(
    payload: CheckInRequest,
    admin: AdminUserDep,
    service: TicketingServiceDep,
) -> dict[str, object]:
    outcome, ticket = service.check_in_ticket(
        ticket_public_id=payload.ticket_public_id,
        event_id=payload.event_id,
        staff_user_id=admin.id,
    )
    return {
        "outcome": outcome,
        "ticket": (
            {
                "public_id": ticket.public_id,
                "event_id": ticket.event_id,
                "status": ticket.status.value,
            }
            if ticket is not None
            else None
        ),
    }
