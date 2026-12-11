"""Authentication and authorization API tests (FR-01 to FR-03, TC-A01 to TC-A10)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.config import Settings
from app.domain.records import EventCategory, UserRole
from app.infrastructure.database import create_session_factory
from app.main import create_app
from app.repositories.event_repository import EventRepository
from app.repositories.user_repository import UserRepository
from app.security.passwords import hash_password
from tests.support.fixed_clock import FixedClock


def test_register_succeeds_with_user_role_and_hides_password(api_client: TestClient) -> None:
    """TC-A01: valid registration returns 201, role 'user', and never leaks password."""
    response = api_client.post(
        "/api/auth/register",
        json={
            "name": "Alice",
            "email": "Alice@Test.Local",
            "password": "StrongPassword123",
            "role": "admin",  # client-supplied role must be ignored (security design)
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Alice"
    assert data["email"] == "alice@test.local"
    assert data["role"] == "user"
    assert "password" not in data
    assert "password_hash" not in data


def test_register_rejects_duplicate_email_with_validation_error(api_client: TestClient) -> None:
    """TC-A02: duplicate email returns VALIDATION_ERROR naming email field."""
    payload = {
        "name": "Alice",
        "email": "user@test.local",
        "password": "StrongPassword123",
    }
    first = api_client.post("/api/auth/register", json=payload)
    assert first.status_code == 201

    second = api_client.post("/api/auth/register", json=payload)
    assert second.status_code in {400, 409}
    body = second.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert "email" in str(body["error"]).lower()


def test_register_rejects_invalid_email_and_weak_password(api_client: TestClient) -> None:
    """TC-A03 & TC-A04: invalid email and short password return 400 VALIDATION_ERROR."""
    bad_email = api_client.post(
        "/api/auth/register",
        json={"name": "Bob", "email": "not-an-email", "password": "StrongPassword123"},
    )
    assert bad_email.status_code == 400
    assert bad_email.json()["error"]["code"] == "VALIDATION_ERROR"

    weak_pw = api_client.post(
        "/api/auth/register",
        json={"name": "Bob", "email": "bob@test.local", "password": "short"},
    )
    assert weak_pw.status_code == 400
    assert weak_pw.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_succeeds_and_rejects_wrong_password_or_unknown_email_uniformly(
    api_client: TestClient,
) -> None:
    """TC-A05, TC-A06, TC-A07: valid login returns token; wrong creds share identical message."""
    api_client.post(
        "/api/auth/register",
        json={"name": "User", "email": "user@test.local", "password": "StrongPassword123"},
    )

    ok = api_client.post(
        "/api/auth/login",
        json={"email": "USER@test.local", "password": "StrongPassword123"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert isinstance(body["access_token"], str) and len(body["access_token"]) > 20
    assert body["token_type"] == "bearer"
    assert body["user"]["role"] == "user"

    wrong_pw = api_client.post(
        "/api/auth/login",
        json={"email": "user@test.local", "password": "WrongPassword123"},
    )
    unknown = api_client.post(
        "/api/auth/login",
        json={"email": "nobody@test.local", "password": "StrongPassword123"},
    )
    assert wrong_pw.status_code == 401
    assert unknown.status_code == 401
    assert wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert unknown.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert wrong_pw.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_protected_endpoint_rejects_missing_and_malformed_tokens(
    api_client: TestClient,
) -> None:
    """TC-A08 & TC-A09: missing or malformed token returns 401 UNAUTHENTICATED."""
    no_token = api_client.get("/api/auth/me")
    assert no_token.status_code == 401
    assert no_token.json()["error"]["code"] == "UNAUTHENTICATED"

    bad_token = api_client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )
    assert bad_token.status_code == 401
    assert bad_token.json()["error"]["code"] == "UNAUTHENTICATED"


def test_admin_guard_rejects_regular_user_and_allows_admin(
    api_client: TestClient,
    api_engine: Engine,
) -> None:
    """TC-A10: regular user receives 403 FORBIDDEN on admin-only routes; admin passes."""
    api_client.post(
        "/api/auth/register",
        json={"name": "Regular", "email": "user@test.local", "password": "StrongPassword123"},
    )
    user_token = api_client.post(
        "/api/auth/login",
        json={"email": "user@test.local", "password": "StrongPassword123"},
    ).json()["access_token"]

    denied = api_client.get(
        "/api/auth/admin-check",
        headers={"Authorization": f"Bearer {user_token}"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "FORBIDDEN"

    # Seed an admin user directly in DB and verify access
    session_factory = create_session_factory(api_engine)
    with session_factory() as session:
        UserRepository(session).create(
            name="Admin",
            email="admin@test.local",
            password_hash=hash_password("AdminPassword123"),
            role=UserRole.ADMIN,
        )
        session.commit()

    admin_token = api_client.post(
        "/api/auth/login",
        json={"email": "admin@test.local", "password": "AdminPassword123"},
    ).json()["access_token"]

    allowed = api_client.get(
        "/api/auth/admin-check",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["role"] == "admin"

    with api_engine.begin() as conn:
        conn.execute(text("DELETE FROM users"))


def test_cookie_auth_login_session_restore_csrf_and_logout(
    api_client: TestClient,
    api_engine: Engine,
) -> None:
    """Cookie auth sets HttpOnly + CSRF cookies, guards mutations, and logs out."""
    api_client.post(
        "/api/auth/register",
        json={"name": "Cookie User", "email": "cookie@test.local", "password": "Password123"},
    )

    login_resp = api_client.post(
        "/api/auth/login",
        json={"email": "cookie@test.local", "password": "Password123"},
    )
    assert login_resp.status_code == 200
    assert "access_token" in login_resp.cookies
    assert "csrf_token" in login_resp.cookies
    set_cookie_headers = login_resp.headers.get_list("set-cookie")
    access_cookie_header = next(h for h in set_cookie_headers if h.startswith("access_token="))
    assert "httponly" in access_cookie_header.lower()
    assert "samesite=lax" in access_cookie_header.lower()

    # Session restoration via cookie on GET /api/auth/me works without Authorization header
    me_resp = api_client.get("/api/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "cookie@test.local"

    # Mutating request via cookie WITHOUT X-CSRF-Token is rejected with 403 FORBIDDEN
    # First seed an event to test booking endpoint CSRF guard
    session_factory = create_session_factory(api_engine)
    with session_factory() as session:
        ev = EventRepository(session).create(
            event_code="CSRF-1",
            name="CSRF Show",
            venue="Hall",
            category=EventCategory.CONCERT,
            starts_at=datetime.now(UTC) + timedelta(days=5),
            price_cents=2500,
            total_seats=10,
        )
        session.commit()
        ev_id = ev.id

    csrf_missing = api_client.post(f"/api/events/{ev_id}/book", json={"tickets": 1})
    assert csrf_missing.status_code == 403
    assert csrf_missing.json()["error"]["code"] == "FORBIDDEN"

    csrf_wrong = api_client.post(
        f"/api/events/{ev_id}/book",
        json={"tickets": 1},
        headers={"X-CSRF-Token": "wrong-csrf-token"},
    )
    assert csrf_wrong.status_code == 403

    csrf_token = login_resp.cookies["csrf_token"]
    csrf_ok = api_client.post(
        f"/api/events/{ev_id}/book",
        json={"tickets": 1},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert csrf_ok.status_code == 201

    # Logout without X-CSRF-Token is rejected with 403 FORBIDDEN when session cookie exists
    logout_no_csrf = api_client.post("/api/auth/logout")
    assert logout_no_csrf.status_code == 403

    # Logout with valid CSRF clears cookies so subsequent /me returns 401
    logout_resp = api_client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert logout_resp.status_code == 200
    after_logout = api_client.get("/api/auth/me")
    assert after_logout.status_code == 401


def test_production_cookie_attributes_on_login_and_logout(
    api_settings: Settings,
    api_engine: Engine,
    test_clock: FixedClock,
) -> None:
    """Production login and logout cookies include Secure and expected HttpOnly/SameSite flags."""
    mock_redis = MagicMock()
    mock_redis.incr.return_value = 1
    prod_settings = Settings(
        app_env="production",
        database_url=api_settings.database_url,
        redis_url=api_settings.redis_url,
        jwt_secret="production-grade-secret-key-at-least-32-bytes-long",
        auth_rate_limit_fail_closed=False,
    )
    session_factory = create_session_factory(api_engine)
    prod_app = create_app(
        settings=prod_settings,
        session_factory=session_factory,
        clock=test_clock,
        redis_client=mock_redis,
    )
    try:
        with TestClient(prod_app) as prod_client:
            prod_client.post(
                "/api/auth/register",
                json={"name": "Prod User", "email": "prod@test.local", "password": "Password123"},
            )
            login_resp = prod_client.post(
                "/api/auth/login",
                json={"email": "prod@test.local", "password": "Password123"},
            )
            assert login_resp.status_code == 200
            set_cookies = login_resp.headers.get_list("set-cookie")
            access_header = next(h for h in set_cookies if h.startswith("access_token="))
            csrf_header = next(h for h in set_cookies if h.startswith("csrf_token="))
            assert "httponly" in access_header.lower()
            assert "secure" in access_header.lower()
            assert "samesite=lax" in access_header.lower()
            assert "httponly" not in csrf_header.lower()
            assert "secure" in csrf_header.lower()
            assert "samesite=lax" in csrf_header.lower()

            csrf_token = login_resp.cookies["csrf_token"]
            logout_resp = prod_client.post(
                "/api/auth/logout",
                headers={"X-CSRF-Token": csrf_token},
            )
            assert logout_resp.status_code == 200
            logout_cookies = logout_resp.headers.get_list("set-cookie")
            del_access = next(h for h in logout_cookies if h.startswith("access_token="))
            del_csrf = next(h for h in logout_cookies if h.startswith("csrf_token="))
            assert "httponly" in del_access.lower()
            assert "secure" in del_access.lower()
            assert "max-age=0" in del_access.lower()
            assert "secure" in del_csrf.lower()
            assert "max-age=0" in del_csrf.lower()
    finally:
        with api_engine.begin() as conn:
            conn.execute(text("DELETE FROM users"))
