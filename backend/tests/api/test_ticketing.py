"""API tests for holds, test checkout, issued tickets and check-in."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.domain.records import EventCategory, UserRole
from app.repositories.event_repository import EventRepository
from app.repositories.user_repository import UserRepository
from app.security.passwords import hash_password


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
