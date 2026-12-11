"""Local E2E server runner bound strictly to tickets_test and Redis DB 1."""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import Settings, load_settings
from app.infrastructure.database import create_db_engine, create_session_factory
from app.infrastructure.redis import create_redis_client
from app.main import create_app
from app.seed import seed_database

BACKEND_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIST = BACKEND_ROOT.parent / "frontend" / "dist"


def main() -> None:
    base = load_settings(env_file=BACKEND_ROOT.parent / ".env")
    test_db_url = base.test_database_url or base.database_url
    if "tickets_test" not in test_db_url:
        raise RuntimeError(f"Refusing to run E2E against non-test DB: {test_db_url}")

    redis_url = base.redis_url.rsplit("/", 1)[0] + "/1"
    e2e_settings = Settings(
        app_env="test",
        database_url=test_db_url,
        redis_url=redis_url,
        jwt_secret="e2e-test-secret-key-with-at-least-32-bytes",
        jwt_ttl_minutes=60,
        log_level="WARNING",
        port=int(os.environ.get("E2E_PORT", "8010")),
        seed_admin_email="e2e-admin@test.local",
        seed_admin_password="E2eAdminPass123!",
        test_database_url=test_db_url,
        auth_rate_limit_per_minute=100,
    )

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", test_db_url)
    command.upgrade(cfg, "head")

    engine = create_db_engine(test_db_url)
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

    session_factory = create_session_factory(engine)
    with session_factory() as session:
        seed_database(
            session,
            admin_email=e2e_settings.seed_admin_email,
            admin_password=e2e_settings.seed_admin_password,
        )

    redis_client = create_redis_client(redis_url)
    redis_client.flushdb()

    application = create_app(
        settings=e2e_settings,
        session_factory=session_factory,
        redis_client=redis_client,
        static_dir=FRONTEND_DIST,
    )
    uvicorn.run(
        application,
        host="127.0.0.1",
        port=e2e_settings.port,
        log_level="warning",
        timeout_graceful_shutdown=1,
    )


if __name__ == "__main__":
    main()
