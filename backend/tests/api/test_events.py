"""Events API tests (FR-04 to FR-08, BR-01, BR-11, BR-12, TC-E01 to TC-E15, TC-A13)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.domain.records import UserRole
from app.infrastructure.database import create_session_factory
from app.repositories.booking_repository import BookingRepository
from app.repositories.user_repository import UserRepository
from app.security.passwords import hash_password
from tests.support.fixed_clock import FixedClock


def _create_user_and_login(
    api_client: TestClient,
    api_engine: Engine,
    *,
    email: str,
    role: UserRole,
) -> tuple[int, str]:
    session_factory = create_session_factory(api_engine)
    with session_factory() as session:
        user = UserRepository(session).create(
            name="Test Account",
            email=email,
            password_hash=hash_password("Password123"),
            role=role,
        )
        session.commit()
        user_id = user.id

    resp = api_client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password123"},
    )
    assert resp.status_code == 200
    return user_id, resp.json()["access_token"]


def _event_payload(
    *,
    event_code: str = "EVT-100",
    name: str = "Rock Fest",
    venue: str = "City Arena",
    category: str = "concert",
    starts_at: str = "2026-12-20T18:30:00Z",
    price_cents: int = 4500,
    total_seats: int = 100,
) -> dict[str, object]:
    return {
        "event_code": event_code,
        "name": name,
        "venue": venue,
        "category": category,
        "starts_at": starts_at,
        "price_cents": price_cents,
        "total_seats": total_seats,
    }


def test_api_docs_endpoint_is_available(api_client: TestClient) -> None:
    """TC-A13: /api/docs returns 200 OpenAPI page."""
    response = api_client.get("/api/docs")
    assert response.status_code == 200
    assert "Swagger UI" in response.text or "openapi" in response.text.lower()


def test_admin_creates_event_and_rejects_duplicate_code_or_invalid_fields(
    api_client: TestClient,
    api_engine: Engine,
) -> None:
    """TC-E01, TC-E02, TC-E03: create event, reject duplicate code (409), reject missing field."""
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    headers = {"Authorization": f"Bearer {admin_token}"}

    created = api_client.post("/api/events", json=_event_payload(), headers=headers)
    assert created.status_code == 201
    body = created.json()
    assert body["event_code"] == "EVT-100"
    assert body["seats_available"] == 100
    assert body["total_seats"] == 100
    assert body["price_cents"] == 4500

    duplicate = api_client.post("/api/events", json=_event_payload(), headers=headers)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "EVENT_CODE_EXISTS"

    missing = api_client.post(
        "/api/events",
        json={"event_code": "EVT-101", "name": "Incomplete"},
        headers=headers,
    )
    assert missing.status_code == 400
    assert missing.json()["error"]["code"] == "VALIDATION_ERROR"


def test_list_upcoming_events_excludes_past_and_paginates(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """TC-E04 & TC-E05: GET /api/events hides past events and returns paginated metadata."""
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    headers = {"Authorization": f"Bearer {admin_token}"}
    now = test_clock.now()

    past_time = (now - timedelta(hours=2)).isoformat().replace("+00:00", "Z")
    api_client.post(
        "/api/events",
        json=_event_payload(event_code="PAST-1", name="Yesterday", starts_at=past_time),
        headers=headers,
    )
    for i in range(1, 4):
        future = (now + timedelta(days=i)).isoformat().replace("+00:00", "Z")
        api_client.post(
            "/api/events",
            json=_event_payload(event_code=f"FUT-{i}", name=f"Future {i}", starts_at=future),
            headers=headers,
        )

    page1 = api_client.get("/api/events?page=1&limit=2")
    assert page1.status_code == 200
    data1 = page1.json()
    assert data1["page"] == 1
    assert data1["limit"] == 2
    assert data1["total"] == 3
    assert [item["event_code"] for item in data1["items"]] == ["FUT-1", "FUT-2"]

    page2 = api_client.get("/api/events?page=2&limit=2")
    assert page2.status_code == 200
    assert [item["event_code"] for item in page2.json()["items"]] == ["FUT-3"]


def test_search_events_filters_by_all_criteria_and_validates_ranges(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """TC-E06 to TC-E10b: search by name, venue, category, date range, price range."""
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    headers = {"Authorization": f"Bearer {admin_token}"}
    now = test_clock.now()

    api_client.post(
        "/api/events",
        json=_event_payload(
            event_code="C-1",
            name="Jazz Night",
            venue="Blue Note Hall",
            category="concert",
            starts_at=(now + timedelta(days=2)).isoformat().replace("+00:00", "Z"),
            price_cents=3000,
        ),
        headers=headers,
    )
    api_client.post(
        "/api/events",
        json=_event_payload(
            event_code="K-1",
            name="Tech Summit",
            venue="Grand Expo",
            category="conference",
            starts_at=(now + timedelta(days=10)).isoformat().replace("+00:00", "Z"),
            price_cents=12000,
        ),
        headers=headers,
    )

    by_name = api_client.get("/api/events/search?name=jazz")
    assert by_name.status_code == 200
    assert [e["event_code"] for e in by_name.json()["items"]] == ["C-1"]

    by_venue = api_client.get("/api/events/search?venue=expo")
    assert [e["event_code"] for e in by_venue.json()["items"]] == ["K-1"]

    by_cat = api_client.get("/api/events/search?category=conference")
    assert [e["event_code"] for e in by_cat.json()["items"]] == ["K-1"]

    from_str = (now + timedelta(days=5)).isoformat().replace("+00:00", "Z")
    to_str = (now + timedelta(days=15)).isoformat().replace("+00:00", "Z")
    by_date = api_client.get("/api/events/search", params={"from": from_str, "to": to_str})
    assert by_date.status_code == 200
    assert [e["event_code"] for e in by_date.json()["items"]] == ["K-1"]

    by_price = api_client.get("/api/events/search?min_price=2500&max_price=5000")
    assert [e["event_code"] for e in by_price.json()["items"]] == ["C-1"]

    bad_range = api_client.get("/api/events/search", params={"from": to_str, "to": from_str})
    assert bad_range.status_code == 400
    assert bad_range.json()["error"]["code"] == "VALIDATION_ERROR"


def test_update_event_enforces_unique_code_and_capacity_floor(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """TC-E11, TC-E12, TC-E13: update works, duplicate code -> 409, seats < booked -> 409."""
    user_id, _ = _create_user_and_login(
        api_client, api_engine, email="user@test.local", role=UserRole.USER
    )
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    headers = {"Authorization": f"Bearer {admin_token}"}

    ev1 = api_client.post(
        "/api/events", json=_event_payload(event_code="UPD-1", total_seats=10), headers=headers
    ).json()
    api_client.post(
        "/api/events", json=_event_payload(event_code="UPD-2", total_seats=10), headers=headers
    )

    # Simulate 4 booked seats directly so we can test BR-12 independently of P5
    session_factory = create_session_factory(api_engine)
    with session_factory() as session:
        BookingRepository(session).create(
            user_id=user_id,
            event_id=ev1["id"],
            tickets=4,
            unit_price_cents=4500,
            total_cents=18000,
            booked_at=test_clock.now(),
        )
        from sqlalchemy import text

        session.execute(
            text("UPDATE events SET seats_available = 6 WHERE id = :id"),
            {"id": ev1["id"]},
        )
        session.commit()

    # Valid update (total_seats reduced to 6 -> seats_available becomes 2)
    updated = api_client.put(
        f"/api/events/{ev1['id']}",
        json=_event_payload(event_code="UPD-1", name="Renamed Show", total_seats=6),
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed Show"
    assert updated.json()["seats_available"] == 2

    # Duplicate code rejected
    dup_code = api_client.put(
        f"/api/events/{ev1['id']}",
        json=_event_payload(event_code="UPD-2", total_seats=6),
        headers=headers,
    )
    assert dup_code.status_code == 409
    assert dup_code.json()["error"]["code"] == "EVENT_CODE_EXISTS"

    # Below booked seats (4) rejected with 409 SEATS_BELOW_BOOKED
    below_booked = api_client.put(
        f"/api/events/{ev1['id']}",
        json=_event_payload(event_code="UPD-1", total_seats=3),
        headers=headers,
    )
    assert below_booked.status_code == 409
    assert below_booked.json()["error"]["code"] == "SEATS_BELOW_BOOKED"


def test_delete_event_succeeds_when_unbooked_and_blocks_with_confirmed_bookings(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """TC-E14 & TC-E15: delete unbooked -> 204; delete with confirmed bookings -> 409."""
    user_id, _ = _create_user_and_login(
        api_client, api_engine, email="user@test.local", role=UserRole.USER
    )
    _, admin_token = _create_user_and_login(
        api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN
    )
    headers = {"Authorization": f"Bearer {admin_token}"}

    ev_free = api_client.post(
        "/api/events", json=_event_payload(event_code="DEL-FREE"), headers=headers
    ).json()
    ev_booked = api_client.post(
        "/api/events", json=_event_payload(event_code="DEL-BOOKED"), headers=headers
    ).json()

    session_factory = create_session_factory(api_engine)
    with session_factory() as session:
        BookingRepository(session).create(
            user_id=user_id,
            event_id=ev_booked["id"],
            tickets=2,
            unit_price_cents=4500,
            total_cents=9000,
            booked_at=datetime.now(UTC),
        )
        session.commit()

    blocked = api_client.delete(f"/api/events/{ev_booked['id']}", headers=headers)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "EVENT_HAS_BOOKINGS"
    assert api_client.get(f"/api/events/{ev_booked['id']}").status_code == 200

    deleted = api_client.delete(f"/api/events/{ev_free['id']}", headers=headers)
    assert deleted.status_code == 204
    assert api_client.get(f"/api/events/{ev_free['id']}").status_code == 404
