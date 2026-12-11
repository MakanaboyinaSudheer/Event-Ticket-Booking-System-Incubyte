"""Application entry point.

Builds the FastAPI application and registers routes. Business rules live in
``app.domain``; this module only wires the HTTP layer (document 2, section 2.1).
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from redis import Redis
from sqlalchemy.orm import Session, sessionmaker

from app.api.auth import router as auth_router
from app.api.bookings import router as bookings_router
from app.api.errors import register_exception_handlers
from app.api.events import router as events_router
from app.config import Settings, load_settings
from app.domain.clock import Clock, SystemClock
from app.infrastructure.database import (
    check_database_health,
    create_db_engine,
    create_session_factory,
)
from app.infrastructure.redis import create_redis_client


def create_app(
    *,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    clock: Clock | None = None,
    redis_client: Redis | None = None,
    db_health_check: Callable[[], bool] | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_settings = settings or load_settings()
    resolved_clock: Clock = clock or SystemClock()

    if session_factory is None:
        engine = create_db_engine(resolved_settings.database_url)
        resolved_session_factory = create_session_factory(engine)
    else:
        engine = None
        resolved_session_factory = session_factory

    if db_health_check is None:
        health_engine = (
            engine if engine is not None else resolved_session_factory.kw.get("bind")  # type: ignore[assignment]
        )

        def _default_health_check() -> bool:
            if health_engine is None:
                return False
            return check_database_health(health_engine)

        health_check_fn = _default_health_check
    else:
        health_check_fn = db_health_check

    application = FastAPI(
        title="Event Ticket Booking System",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )
    application.state.settings = resolved_settings
    application.state.session_factory = resolved_session_factory
    application.state.clock = resolved_clock
    application.state.redis_client = (
        redis_client
        if redis_client is not None
        else create_redis_client(resolved_settings.redis_url)
    )

    register_exception_handlers(application)
    application.include_router(auth_router)
    application.include_router(events_router)
    application.include_router(bookings_router)

    @application.get("/api/health", tags=["system"])
    def health() -> JSONResponse:
        """Liveness and database connectivity check (document 2, section 2.11)."""
        if not health_check_fn():
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "error", "database": "unavailable"},
            )
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "ok", "database": "ok"},
        )

    return application


app = create_app()
