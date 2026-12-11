"""Shared fixtures for MySQL integration tests (document 4, section 4.4)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, load_settings
from app.infrastructure.database import create_db_engine, create_session_factory

BACKEND_ROOT = Path(__file__).resolve().parents[2]


def make_alembic_config(database_url: str) -> Config:
    """Build an Alembic Config pointing at the requested database URL."""
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    return cfg


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Load settings configured for integration testing against tickets_test."""
    base = load_settings()
    target_url = base.test_database_url or base.database_url
    if "tickets_test" not in target_url:
        pytest.fail(
            f"Refusing to run destructive integration tests against non-test DB: {target_url}"
        )
    return Settings(
        app_env="test",
        database_url=target_url,
        redis_url=base.redis_url,
        jwt_secret=base.jwt_secret,
        jwt_ttl_minutes=base.jwt_ttl_minutes,
        log_level=base.log_level,
        port=base.port,
        seed_admin_email=base.seed_admin_email,
        seed_admin_password=base.seed_admin_password,
        test_database_url=target_url,
    )


@pytest.fixture(scope="session")
def db_engine(test_settings: Settings) -> Iterator[Engine]:
    """Create a SQLAlchemy engine bound to tickets_test and apply migrations cleanly."""
    engine = create_db_engine(test_settings.database_url)
    alembic_cfg = make_alembic_config(test_settings.database_url)
    command.downgrade(alembic_cfg, "base")
    command.upgrade(alembic_cfg, "head")
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Iterator[Session]:
    """Provide a clean database session per test, wiping rows afterward."""
    factory: sessionmaker[Session] = create_session_factory(db_engine)
    session = factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        with db_engine.begin() as conn:
            conn.execute(text("DELETE FROM bookings"))
            conn.execute(text("DELETE FROM events"))
            conn.execute(text("DELETE FROM users"))
