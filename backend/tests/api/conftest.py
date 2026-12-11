"""Shared fixtures for API tests against tickets_test MySQL and Redis."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.config import Settings, load_settings
from app.infrastructure.database import create_db_engine, create_session_factory
from app.infrastructure.redis import create_redis_client
from app.main import create_app
from tests.support.fixed_clock import FixedClock

BACKEND_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="session")
def api_settings() -> Settings:
    """Load test settings pointing exclusively at tickets_test."""
    base = load_settings()
    target_url = base.test_database_url or base.database_url
    if "tickets_test" not in target_url:
        pytest.fail(f"Refusing to run API tests against non-test DB: {target_url}")
    redis_url = base.redis_url.rsplit("/", 1)[0] + "/1"
    return Settings(
        app_env="test",
        database_url=target_url,
        redis_url=redis_url,
        jwt_secret="api-test-secret-key-with-at-least-32-bytes",
        jwt_ttl_minutes=60,
        log_level="WARNING",
        port=base.port,
        test_database_url=target_url,
    )


@pytest.fixture(scope="session")
def api_engine(api_settings: Settings) -> Iterator[Engine]:
    """Ensure tickets_test schema is migrated for API tests."""
    engine = create_db_engine(api_settings.database_url)
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", api_settings.database_url)
    command.upgrade(cfg, "head")
    yield engine
    engine.dispose()


@pytest.fixture()
def test_clock() -> FixedClock:
    """Deterministic clock for API tests."""
    return FixedClock(datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC))


def _clear_api_tables(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM ticket_check_ins"))
        conn.execute(text("DELETE FROM issued_tickets"))
        conn.execute(text("DELETE FROM notification_outbox"))
        conn.execute(text("DELETE FROM refunds"))
        conn.execute(text("DELETE FROM payments"))
        conn.execute(text("DELETE FROM reservation_holds"))
        conn.execute(text("DELETE FROM booking_items"))
        conn.execute(text("DELETE FROM bookings"))
        conn.execute(text("DELETE FROM ticket_types"))
        conn.execute(text("DELETE FROM events"))
        conn.execute(text("DELETE FROM users"))


@pytest.fixture()
def api_client(
    api_settings: Settings,
    api_engine: Engine,
    test_clock: FixedClock,
) -> Iterator[TestClient]:
    """FastAPI TestClient backed by tickets_test with clean tables per test."""
    _clear_api_tables(api_engine)
    session_factory = create_session_factory(api_engine)
    redis_client = create_redis_client(api_settings.redis_url)
    redis_client.flushdb()
    app = create_app(
        settings=api_settings,
        session_factory=session_factory,
        clock=test_clock,
        redis_client=redis_client,
    )
    with TestClient(app) as client:
        yield client
    redis_client.flushdb()
    redis_client.close()
    _clear_api_tables(api_engine)
