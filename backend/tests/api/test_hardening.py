"""Non-functional API tests: rate limits, security headers, request IDs, and SPA fallback."""

from __future__ import annotations

import logging
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import Engine

from app.config import Settings
from app.infrastructure.database import create_session_factory
from app.infrastructure.redis import create_redis_client
from app.main import create_app


def test_security_headers_and_request_id_are_present(
    api_client: TestClient,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """TC-N04 & TC-N06: security headers and X-Request-Id returned and logged."""
    with caplog.at_level(logging.INFO):
        response = api_client.get("/api/health", headers={"X-Request-Id": "req-abc-123"})

    assert response.status_code == 200
    assert response.headers["X-Request-Id"] == "req-abc-123"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "Referrer-Policy" in response.headers
    assert "Content-Security-Policy" in response.headers
    assert any("req-abc-123" in record.getMessage() for record in caplog.records)

    generated = api_client.get("/api/health")
    assert generated.headers.get("X-Request-Id")


def test_auth_endpoints_are_rate_limited_via_redis(
    api_settings: Settings,
    api_engine: Engine,
) -> None:
    """TC-N03: repeated auth requests past threshold return 429 RATE_LIMITED."""
    strict_settings = Settings(
        app_env="test",
        database_url=api_settings.database_url,
        redis_url=api_settings.redis_url,
        jwt_secret=api_settings.jwt_secret,
        jwt_ttl_minutes=60,
        log_level="INFO",
        port=api_settings.port,
        auth_rate_limit_per_minute=3,
    )
    redis_client = create_redis_client(strict_settings.redis_url)
    redis_client.flushdb()
    app = create_app(
        settings=strict_settings,
        session_factory=create_session_factory(api_engine),
        redis_client=redis_client,
    )

    try:
        with TestClient(app) as client:
            for _ in range(3):
                resp = client.post(
                    "/api/auth/login",
                    json={"email": "nobody@test.local", "password": "wrong"},
                )
                assert resp.status_code == 401

            limited = client.post(
                "/api/auth/login",
                json={"email": "nobody@test.local", "password": "wrong"},
            )
            assert limited.status_code == 429
            assert limited.json()["error"]["code"] == "RATE_LIMITED"
    finally:
        redis_client.flushdb()
        redis_client.close()


def test_auth_rate_limiter_fails_closed_when_configured_and_recovers(
    api_settings: Settings,
    api_engine: Engine,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When Redis fails and fail_closed=True, auth returns 503 and recovers once Redis returns."""
    strict_settings = Settings(
        app_env="production",
        database_url=api_settings.database_url,
        redis_url=api_settings.redis_url,
        jwt_secret=api_settings.jwt_secret,
        jwt_ttl_minutes=60,
        log_level="INFO",
        port=api_settings.port,
        auth_rate_limit_per_minute=5,
        auth_rate_limit_fail_closed=True,
    )
    flaky_redis = MagicMock()
    flaky_redis.incr.side_effect = RedisConnectionError("redis unreachable")

    app = create_app(
        settings=strict_settings,
        session_factory=create_session_factory(api_engine),
        redis_client=flaky_redis,
    )

    with TestClient(app) as client:
        with caplog.at_level(logging.ERROR):
            blocked = client.post(
                "/api/auth/login",
                json={"email": "nobody@test.local", "password": "wrong"},
            )
        assert blocked.status_code == 503
        assert blocked.json()["error"]["code"] == "RATE_LIMITER_UNAVAILABLE"
        assert any("rate limiter" in r.getMessage().lower() for r in caplog.records)

        # Public event listing / non-auth paths remain available during Redis outage
        events_resp = client.get("/api/events")
        assert events_resp.status_code == 200

        # Recovery when Redis comes back
        flaky_redis.incr.side_effect = None
        flaky_redis.incr.return_value = 1
        recovered = client.post(
            "/api/auth/login",
            json={"email": "nobody@test.local", "password": "wrong"},
        )
        assert recovered.status_code == 401
        assert recovered.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_auth_rate_limiter_fails_open_when_configured_and_logs_warning(
    api_settings: Settings,
    api_engine: Engine,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """When fail_closed=False, Redis outage logs warning and allows auth request."""
    dev_settings = Settings(
        app_env="development",
        database_url=api_settings.database_url,
        redis_url=api_settings.redis_url,
        jwt_secret=api_settings.jwt_secret,
        jwt_ttl_minutes=60,
        log_level="INFO",
        port=api_settings.port,
        auth_rate_limit_per_minute=5,
        auth_rate_limit_fail_closed=False,
    )
    down_redis = MagicMock()
    down_redis.incr.side_effect = RedisConnectionError("redis down")

    app = create_app(
        settings=dev_settings,
        session_factory=create_session_factory(api_engine),
        redis_client=down_redis,
    )

    with TestClient(app) as client, caplog.at_level(logging.WARNING):
        resp = client.post(
            "/api/auth/login",
            json={"email": "nobody@test.local", "password": "wrong"},
        )
    assert resp.status_code == 401
    assert any("fail-open" in r.getMessage().lower() for r in caplog.records)


def test_serves_built_spa_index_and_client_routes_from_static_dir(
    api_settings: Settings,
    api_engine: Engine,
    tmp_path: Path,
) -> None:
    """Unknown non-/api routes serve index.html; unknown /api routes still return 404."""
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "app.js").write_text("console.log('ok');", encoding="utf-8")
    (tmp_path / "index.html").write_text("<html><body>TicketVault SPA</body></html>")

    app = create_app(
        settings=api_settings,
        session_factory=create_session_factory(api_engine),
        static_dir=tmp_path,
    )
    with TestClient(app) as client:
        root = client.get("/")
        assert root.status_code == 200
        assert "TicketVault SPA" in root.text

        deep_route = client.get("/bookings")
        assert deep_route.status_code == 200
        assert "TicketVault SPA" in deep_route.text

        asset = client.get("/assets/app.js")
        assert asset.status_code == 200
        assert "console.log('ok')" in asset.text

        missing_api = client.get("/api/does-not-exist")
        assert missing_api.status_code == 404


def test_lifespan_disposes_owned_resources_without_errors(api_settings: Settings) -> None:
    """FastAPI lifespan cleanly initializes and closes owned DB engine and Redis client."""
    app = create_app(settings=api_settings)
    with TestClient(app) as client:
        resp = client.get("/api/health")
        assert resp.status_code == 200
    assert app.state.owned_engine is not None
    assert app.state.owned_redis is not None
