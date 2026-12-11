"""Bookings API tests (FR-09 to FR-12, BR-02 to BR-10, TC-B01 to TC-B20, TC-N02, TC-N03b)."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine, event

from app.domain.records import UserRole
from app.infrastructure.database import create_session_factory
from app.repositories.user_repository import UserRepository
from app.security.passwords import hash_password
from tests.support.fixed_clock import FixedClock


def _create_user_and_login(
    api_client: TestClient,
    api_engine: Engine,
    *,
    email: str,
    role: UserRole = UserRole.USER,
) -> tuple[int, str]:
    session_factory = create_session_factory(api_engine)
    with session_factory() as session:
        user = UserRepository(session).create(
            name=email.split("@")[0].title(),
            email=email,
            password_hash=hash_password("Password123"),
            role=role,
        )
        session.commit()
        user_id = user.id

    login = api_client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password123"},
    )
    assert login.status_code == 200
    token = str(login.json()["access_token"])
    api_client.cookies.clear()
    return user_id, token


def _create_event(
    api_client: TestClient,
    admin_token: str,
    *,
    event_code: str = "BK-100",
    starts_at: str,
    price_cents: int = 4500,
    total_seats: int = 10,
) -> dict[str, object]:
    resp = api_client.post(
        "/api/events",
        json={
            "event_code": event_code,
            "name": "Symphony Night",
            "venue": "Grand Hall",
            "category": "concert",
            "starts_at": starts_at,
            "price_cents": price_cents,
            "total_seats": total_seats,
        },
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert resp.status_code == 201
    return resp.json()


def test_book_tickets_validates_quantity_availability_and_start_time(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """TC-B01 to TC-B08: booking validation, price snapshot, seat deduction, past-event check."""
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    _, user_token = _create_user_and_login(api_client, api_engine, email="user@test.local")
    user_headers = {"Authorization": f"Bearer {user_token}"}

    future_start = (test_clock.now() + timedelta(days=2)).isoformat().replace("+00:00", "Z")
    event = _create_event(
        api_client,
        admin_token,
        event_code="BK-VALID",
        starts_at=future_start,
        price_cents=4500,
        total_seats=5,
    )
    event_id = event["id"]

    # Invalid counts do not alter seats
    for bad_qty in (0, -1, 1.5):
        resp = api_client.post(
            f"/api/events/{event_id}/book",
            json={"tickets": bad_qty},
            headers=user_headers,
        )
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] in {"INVALID_TICKET_COUNT", "VALIDATION_ERROR"}

    # More than available -> 409 SEATS_INSUFFICIENT
    too_many = api_client.post(
        f"/api/events/{event_id}/book",
        json={"tickets": 6},
        headers=user_headers,
    )
    assert too_many.status_code == 409
    assert too_many.json()["error"]["code"] == "SEATS_INSUFFICIENT"
    assert api_client.get(f"/api/events/{event_id}").json()["seats_available"] == 5

    # Valid booking of 3 -> 201, total_cents = 13500, seats_available = 2
    booked = api_client.post(
        f"/api/events/{event_id}/book",
        json={"tickets": 3},
        headers=user_headers,
    )
    assert booked.status_code == 201
    b_data = booked.json()
    assert b_data["tickets"] == 3
    assert b_data["unit_price_cents"] == 4500
    assert b_data["total_cents"] == 13500
    assert b_data["status"] == "confirmed"
    assert api_client.get(f"/api/events/{event_id}").json()["seats_available"] == 2

    # Booking remaining 2 -> seats_available = 0
    booked_rest = api_client.post(
        f"/api/events/{event_id}/book",
        json={"tickets": 2},
        headers=user_headers,
    )
    assert booked_rest.status_code == 201
    assert api_client.get(f"/api/events/{event_id}").json()["seats_available"] == 0

    # Past event rejected
    past_start = (test_clock.now() - timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
    past_event = _create_event(
        api_client,
        admin_token,
        event_code="BK-PAST",
        starts_at=past_start,
        total_seats=10,
    )
    past_resp = api_client.post(
        f"/api/events/{past_event['id']}/book",
        json={"tickets": 1},
        headers=user_headers,
    )
    assert past_resp.status_code == 400
    assert past_resp.json()["error"]["code"] == "EVENT_STARTED"


def test_idempotent_booking_returns_original_and_rejects_mismatched_body(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """TC-N02 & TC-N03b: same Idempotency-Key returns cached booking; different body -> 409."""
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    _, user_token = _create_user_and_login(api_client, api_engine, email="user@test.local")
    future = (test_clock.now() + timedelta(days=3)).isoformat().replace("+00:00", "Z")
    event = _create_event(api_client, admin_token, starts_at=future, total_seats=10)
    event_id = event["id"]

    headers = {"Authorization": f"Bearer {user_token}", "Idempotency-Key": "idem-key-1"}
    first = api_client.post(f"/api/events/{event_id}/book", json={"tickets": 2}, headers=headers)
    assert first.status_code == 201

    retry = api_client.post(f"/api/events/{event_id}/book", json={"tickets": 2}, headers=headers)
    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]
    assert api_client.get(f"/api/events/{event_id}").json()["seats_available"] == 8

    conflict = api_client.post(f"/api/events/{event_id}/book", json={"tickets": 4}, headers=headers)
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"
    assert api_client.get(f"/api/events/{event_id}").json()["seats_available"] == 8


def test_add_seats_requires_admin_and_validates_positive_count(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """TC-B10, TC-B11, TC-B12: admin adds seats; user gets 403; non-positive gets 400."""
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    _, user_token = _create_user_and_login(api_client, api_engine, email="user@test.local")
    future = (test_clock.now() + timedelta(days=3)).isoformat().replace("+00:00", "Z")
    event = _create_event(api_client, admin_token, starts_at=future, total_seats=10)
    event_id = event["id"]

    user_denied = api_client.post(
        f"/api/events/{event_id}/add-seats",
        json={"seats": 20},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert user_denied.status_code == 403

    bad_count = api_client.post(
        f"/api/events/{event_id}/add-seats",
        json={"seats": 0},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert bad_count.status_code == 400
    assert bad_count.json()["error"]["code"] == "VALIDATION_ERROR"

    ok = api_client.post(
        f"/api/events/{event_id}/add-seats",
        json={"seats": 25},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert ok.status_code == 200
    assert ok.json()["total_seats"] == 35
    assert ok.json()["seats_available"] == 35


def test_my_bookings_and_cancellation_rules(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """TC-B13 to TC-B20: own bookings only, owner cancel, double cancel 409, started 400."""
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    _, user_token = _create_user_and_login(api_client, api_engine, email="user@test.local")
    _, other_token = _create_user_and_login(api_client, api_engine, email="other@test.local")

    assert api_client.get("/api/bookings/me").status_code == 401

    future = (test_clock.now() + timedelta(minutes=30)).isoformat().replace("+00:00", "Z")
    event = _create_event(api_client, admin_token, starts_at=future, total_seats=10)
    event_id = event["id"]

    user_booking = api_client.post(
        f"/api/events/{event_id}/book",
        json={"tickets": 3},
        headers={"Authorization": f"Bearer {user_token}"},
    ).json()
    other_booking = api_client.post(
        f"/api/events/{event_id}/book",
        json={"tickets": 2},
        headers={"Authorization": f"Bearer {other_token}"},
    ).json()

    my_list = api_client.get(
        "/api/bookings/me",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert my_list.status_code == 200
    assert my_list.json()["total"] == 1
    assert my_list.json()["items"][0]["id"] == user_booking["id"]

    # Non-owner cannot cancel
    forbidden = api_client.post(
        f"/api/bookings/{user_booking['id']}/cancel",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"

    # Owner cancels -> seats return
    cancelled = api_client.post(
        f"/api/bookings/{user_booking['id']}/cancel",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert api_client.get(f"/api/events/{event_id}").json()["seats_available"] == 8

    # Double cancel -> 409 ALREADY_CANCELLED
    second = api_client.post(
        f"/api/bookings/{user_booking['id']}/cancel",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "ALREADY_CANCELLED"

    # Advance clock past event start (still within 60-minute JWT TTL) -> cancellation rejected
    test_clock.advance(30 * 60)
    too_late = api_client.post(
        f"/api/bookings/{other_booking['id']}/cancel",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert too_late.status_code == 400
    assert too_late.json()["error"]["code"] == "EVENT_STARTED"


def test_my_bookings_executes_constant_queries_without_n_plus_1(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """GET /api/bookings/me joins events in one query instead of 1 query per event."""
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    _, user_token = _create_user_and_login(api_client, api_engine, email="user@test.local")

    future = (test_clock.now() + timedelta(days=2)).isoformat().replace("+00:00", "Z")
    for idx in range(10):
        ev = _create_event(
            api_client,
            admin_token,
            event_code=f"N1-{idx}",
            starts_at=future,
            total_seats=10,
        )
        book = api_client.post(
            f"/api/events/{ev['id']}/book",
            json={"tickets": 1},
            headers={"Authorization": f"Bearer {user_token}"},
        )
        assert book.status_code == 201

    statements: list[str] = []

    def _capture(_conn: object, _cursor: object, statement: str, *_args: object) -> None:
        statements.append(statement)

    event.listen(api_engine, "before_cursor_execute", _capture)
    try:
        resp = api_client.get(
            "/api/bookings/me?page=1&limit=20",
            headers={"Authorization": f"Bearer {user_token}"},
        )
    finally:
        event.remove(api_engine, "before_cursor_execute", _capture)

    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 10
    assert len(data["items"]) == 10
    assert all(item["event"] is not None for item in data["items"])
    # 1 user auth SELECT + 1 COUNT + 1 joined bookings+events SELECT = 3 queries
    assert len(statements) <= 3, f"Expected <= 3 SQL queries, got {len(statements)}: {statements}"
