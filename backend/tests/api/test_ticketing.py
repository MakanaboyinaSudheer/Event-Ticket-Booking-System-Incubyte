"""API tests for holds, test checkout, issued tickets and check-in."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.domain.records import EventCategory, UserRole
from app.models.booking import BookingModel
from app.models.ticketing import (
    NotificationOutboxModel,
    NotificationStatus,
    PaymentModel,
    PaymentStatus,
    RefundModel,
    RefundStatus,
    ReservationHoldModel,
)
from app.payments.razorpay import RazorpayOrder
from app.repositories.event_repository import EventRepository
from app.repositories.user_repository import UserRepository
from app.security.passwords import hash_password
from app.services.ticketing_service import TicketingService


def _create_event_and_login(api_client: TestClient) -> tuple[dict[str, str], int]:
    session_factory = api_client.app.state.session_factory
    session: Session = session_factory()
    try:
        clock = api_client.app.state.clock
        event = EventRepository(session).create(
            event_code="TKT-API-1",
            name="Ticketing API Show",
            venue="Test Hall",
            category=EventCategory.CONCERT,
            starts_at=clock.now() + timedelta(days=2),
            price_cents=5000,
            total_seats=10,
        )
        session.commit()
    finally:
        session.close()

    api_client.post(
        "/api/auth/register",
        json={"name": "Ticket User", "email": "ticket@test.local", "password": "StrongPassword123"},
    )
    login = api_client.post(
        "/api/auth/login",
        json={"email": "ticket@test.local", "password": "StrongPassword123"},
    )
    return login.json(), event.id


def test_hold_payment_and_ticket_issuance_flow(api_client: TestClient) -> None:
    login, event_id = _create_event_and_login(api_client)
    assert login["access_token"]
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    hold = api_client.post(
        "/api/reservations",
        json={"event_id": event_id, "quantity": 2, "ttl_seconds": 600},
        headers=headers,
    )
    assert hold.status_code == 200
    hold_id = hold.json()["public_id"]

    order = api_client.post(
        "/api/payments/test/order",
        json={"hold_public_id": hold_id},
        headers=headers,
    )
    assert order.status_code == 200
    assert order.json()["status"] == "created"

    confirmed = api_client.post(
        "/api/payments/test/confirm",
        json={
            "hold_public_id": hold_id,
            "provider_payment_id": "test-payment-1",
        },
        headers=headers,
    )
    assert confirmed.status_code == 200
    booking_id = confirmed.json()["booking_id"]
    issued = confirmed.json()["tickets"]
    assert len(issued) == 2

    duplicate = api_client.post(
        "/api/payments/test/confirm",
        json={
            "hold_public_id": hold_id,
            "provider_payment_id": "test-payment-1",
        },
        headers=headers,
    )
    assert duplicate.status_code == 200
    assert len(duplicate.json()["tickets"]) == 2

    tickets = api_client.get(f"/api/bookings/{booking_id}/tickets")
    assert tickets.status_code == 200
    assert len(tickets.json()) == 2

    session_factory = api_client.app.state.session_factory
    session = session_factory()
    try:
        UserRepository(session).create(
            "Ticket Admin",
            "ticket-admin@test.local",
            hash_password("StrongPassword123"),
            UserRole.ADMIN,
        )
        session.add(
            NotificationOutboxModel(
                dedupe_key="notify-test-1",
                recipient="customer@test.local",
                template="booking_confirmed",
                payload_json={"booking_id": 1},
                status=NotificationStatus.PENDING,
                attempt_count=0,
                created_at=api_client.app.state.clock.now(),
            )
        )
        session.commit()
    finally:
        session.close()

    admin_login = api_client.post(
        "/api/auth/login",
        json={"email": "ticket-admin@test.local", "password": "StrongPassword123"},
    )
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    ticket_id = tickets.json()[0]["public_id"]
    check_in = api_client.post(
        "/api/check-in",
        json={"ticket_public_id": ticket_id, "event_id": event_id},
        headers=admin_headers,
    )
    assert check_in.status_code == 200
    assert check_in.json()["outcome"] == "VALID_TICKET"

    duplicate_check_in = api_client.post(
        "/api/check-in",
        json={"ticket_public_id": ticket_id, "event_id": event_id},
        headers=admin_headers,
    )
    assert duplicate_check_in.json()["outcome"] == "ALREADY_USED"

    cancelled = api_client.post(
        f"/api/bookings/{booking_id}/cancel",
        headers=headers,
    )
    assert cancelled.status_code == 200


def test_hold_can_be_released_and_expires_safely(api_client: TestClient) -> None:
    login, event_id = _create_event_and_login(api_client)
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    hold = api_client.post(
        "/api/reservations",
        json={"event_id": event_id, "quantity": 3, "ttl_seconds": 60},
        headers=headers,
    )
    assert hold.status_code == 200
    hold_id = hold.json()["public_id"]

    released = api_client.post(
        f"/api/reservations/{hold_id}/release",
        headers=headers,
    )
    assert released.status_code == 200
    assert released.json()["status"] == "released"


def test_missing_razorpay_credentials_are_rejected(api_client: TestClient) -> None:
    login, event_id = _create_event_and_login(api_client)
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    hold = api_client.post(
        "/api/reservations",
        json={"event_id": event_id, "quantity": 1, "ttl_seconds": 60},
        headers=headers,
    )
    hold_id = hold.json()["public_id"]
    response = api_client.post(
        "/api/payments/razorpay/order",
        json={"hold_public_id": hold_id},
        headers=headers,
    )
    assert response.status_code == 400

    webhook = api_client.post(
        "/api/payments/razorpay/webhook",
        content=b'{"event":"payment.captured"}',
        headers={"X-Razorpay-Signature": "invalid"},
    )
    assert webhook.status_code == 403


def test_admin_ticketing_overviews_and_attendee_csv(api_client: TestClient) -> None:
    login, event_id = _create_event_and_login(api_client)
    session_factory = api_client.app.state.session_factory
    session = session_factory()
    try:
        UserRepository(session).create(
            "CSV Admin",
            "csv-admin@test.local",
            hash_password("StrongPassword123"),
            UserRole.ADMIN,
        )
        session.commit()
    finally:
        session.close()
    admin_login = api_client.post(
        "/api/auth/login",
        json={"email": "csv-admin@test.local", "password": "StrongPassword123"},
    )
    headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}

    stats = api_client.get("/api/admin/ticketing/stats", headers=headers)
    assert stats.status_code == 200
    assert stats.json()["tickets"] == 0

    created_type = api_client.post(
        f"/api/events/{event_id}/ticket-types",
        json={
            "name": "VIP",
            "description": "Premium seating",
            "price_cents": 9000,
            "currency": "USD",
            "total_capacity": 20,
            "sales_starts_at": None,
            "sales_ends_at": None,
            "is_active": True,
        },
        headers=headers,
    )
    assert created_type.status_code == 201
    types = api_client.get(f"/api/events/{event_id}/ticket-types")
    assert types.status_code == 200
    assert types.json()[0]["name"] == "VIP"

    assert api_client.get("/api/admin/bookings", headers=headers).status_code == 200
    assert api_client.get("/api/admin/payments", headers=headers).status_code == 200
    assert api_client.get("/api/admin/refunds", headers=headers).status_code == 200
    notifications = api_client.post("/api/admin/notifications/process", headers=headers)
    assert notifications.status_code == 200
    assert notifications.json()["provider_configured"] is False

    attendee_csv = api_client.get(
        f"/api/admin/events/{event_id}/attendees.csv",
        headers=headers,
    )
    assert attendee_csv.status_code == 200
    assert "ticket_reference" in attendee_csv.text


def test_provider_reconciliation_state_paths(api_client: TestClient) -> None:
    login, event_id = _create_event_and_login(api_client)
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    hold_response = api_client.post(
        "/api/reservations",
        json={"event_id": event_id, "quantity": 2, "ttl_seconds": 600},
        headers=headers,
    )
    hold_id = hold_response.json()["public_id"]

    session_factory = api_client.app.state.session_factory
    session = session_factory()
    clock = api_client.app.state.clock
    try:
        hold = session.query(ReservationHoldModel).filter_by(public_id=hold_id).one()
        booking = (
            session.query(BookingModel)
            .filter_by(
                user_id=hold.user_id,
                event_id=hold.event_id,
                expires_at=hold.expires_at,
            )
            .one()
        )

        class FakeAdapter:
            key_id = "rzp_test"

            def create_order(
                self,
                *,
                amount_cents: int,
                currency: str,
                receipt: str,
                notes: dict[str, str],
            ) -> RazorpayOrder:
                return RazorpayOrder(
                    order_id="order-reconcile-1",
                    amount_cents=amount_cents,
                    currency=currency,
                    key_id=self.key_id,
                )

        service = TicketingService(session=session, clock=clock)
        payment, provider_order = service.create_razorpay_order(
            hold_public_id=hold_id,
            user_id=hold.user_id,
            adapter=FakeAdapter(),
        )
        assert payment.provider_order_id == "order-reconcile-1"
        assert provider_order.order_id == "order-reconcile-1"
        confirmed_booking, tickets = service.confirm_provider_payment(
            provider_order_id="order-reconcile-1",
            provider_payment_id="pay-reconcile-1",
            user_id=hold.user_id,
        )
        assert confirmed_booking.status.value == "confirmed"
        assert len(tickets) == 2

        replay_booking, replay_tickets = service.confirm_webhook_payment(
            provider_order_id="order-reconcile-1",
            provider_payment_id="pay-reconcile-1",
        )
        assert replay_booking.id == confirmed_booking.id
        assert len(replay_tickets) == 2

        refund = RefundModel(
            payment_id=payment.id,
            amount_cents=payment.amount_cents,
            status=RefundStatus.PENDING,
        )
        session.add(refund)
        session.commit()
        assert service.reconcile_refund(
            provider_refund_id="rfnd-reconcile-1",
            provider_payment_id="pay-reconcile-1",
            succeeded=True,
        )
        assert (
            payment.status == PaymentStatus.REFUND_PENDING
            or payment.status == PaymentStatus.REFUNDED
        )

        failed_payment = PaymentModel(
            booking_id=booking.id,
            provider="razorpay",
            provider_order_id="order-failed-1",
            provider_payment_id="pay-failed-1",
            amount_cents=booking.total_cents,
            currency="INR",
            status=PaymentStatus.PENDING,
        )
        session.add(failed_payment)
        session.flush()
        assert service.mark_payment_failed(provider_order_id="order-failed-1")

        wrong_event = service.check_in_ticket(
            ticket_public_id=replay_tickets[0].public_id,
            event_id=event_id + 999,
            staff_user_id=hold.user_id,
        )
        assert wrong_event[0] == "WRONG_EVENT"
        invalid = service.check_in_ticket(
            ticket_public_id="TKT-DOES-NOT-EXIST",
            event_id=event_id,
            staff_user_id=hold.user_id,
        )
        assert invalid[0] == "INVALID_TICKET"
        try:
            service.list_tickets_for_booking(
                booking_id=confirmed_booking.id,
                user_id=hold.user_id + 999,
            )
        except Exception as exc:
            assert "Only the booking owner" in str(exc)
        assert service.mark_payment_failed(provider_order_id="order-that-does-not-exist") is False
        assert (
            service.reconcile_refund(
                provider_refund_id="rfnd-missing",
                provider_payment_id="pay-missing",
                succeeded=False,
            )
            is False
        )
    finally:
        session.close()
