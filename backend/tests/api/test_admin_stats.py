"""Admin dashboard aggregation endpoint tests (Phase 3.1)."""

from __future__ import annotations

from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.domain.records import UserRole
from app.infrastructure.database import create_session_factory
from app.repositories.user_repository import UserRepository
from app.security.passwords import hash_password
from tests.support.fixed_clock import FixedClock


def _login(
    api_client: TestClient,
    api_engine: Engine,
    *,
    email: str,
    role: UserRole,
) -> str:
    factory = create_session_factory(api_engine)
    with factory() as session:
        UserRepository(session).create(
            name=email.split("@")[0],
            email=email,
            password_hash=hash_password("Password123"),
            role=role,
        )
        session.commit()
    resp = api_client.post("/api/auth/login", json={"email": email, "password": "Password123"})
    assert resp.status_code == 200
    token = str(resp.json()["access_token"])
    api_client.cookies.clear()
    return token


def test_admin_dashboard_stats_requires_admin_and_aggregates_accurately(
    api_client: TestClient,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    assert api_client.get("/api/admin/dashboard/stats").status_code == 401

    user_token = _login(api_client, api_engine, email="user@test.local", role=UserRole.USER)
    admin_token = _login(api_client, api_engine, email="admin@test.local", role=UserRole.ADMIN)

    assert (
        api_client.get(
            "/api/admin/dashboard/stats",
            headers={"Authorization": f"Bearer {user_token}"},
        ).status_code
        == 403
    )

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    user_headers = {"Authorization": f"Bearer {user_token}"}

    # Empty database returns zeros
    empty_stats = api_client.get("/api/admin/dashboard/stats", headers=admin_headers)
    assert empty_stats.status_code == 200
    assert empty_stats.json() == {
        "total_events": 0,
        "total_capacity": 0,
        "total_booked": 0,
        "total_available": 0,
    }

    # Create two events (total capacity 150)
    future = (test_clock.now() + timedelta(days=5)).isoformat().replace("+00:00", "Z")
    ev1 = api_client.post(
        "/api/events",
        json={
            "event_code": "STAT-1",
            "name": "Event 1",
            "venue": "Hall 1",
            "category": "concert",
            "starts_at": future,
            "price_cents": 2500,
            "total_seats": 100,
        },
        headers=admin_headers,
    ).json()
    ev2 = api_client.post(
        "/api/events",
        json={
            "event_code": "STAT-2",
            "name": "Event 2",
            "venue": "Hall 2",
            "category": "sports",
            "starts_at": future,
            "price_cents": 4000,
            "total_seats": 50,
        },
        headers=admin_headers,
    ).json()

    # Book 4 on ev1 and 3 on ev2, then cancel the 3 on ev2 -> only 4 confirmed remain
    api_client.post(f"/api/events/{ev1['id']}/book", json={"tickets": 4}, headers=user_headers)
    b2 = api_client.post(
        f"/api/events/{ev2['id']}/book", json={"tickets": 3}, headers=user_headers
    ).json()
    api_client.post(f"/api/bookings/{b2['id']}/cancel", headers=user_headers)

    stats = api_client.get("/api/admin/dashboard/stats", headers=admin_headers)
    assert stats.status_code == 200
    assert stats.json() == {
        "total_events": 2,
        "total_capacity": 150,
        "total_booked": 4,
        "total_available": 146,
    }
