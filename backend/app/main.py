"""Application entry point.

Builds the FastAPI application and registers routes. Business rules live in
``app.domain``; this module only wires the HTTP layer (document 2, section 2.1).
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse

from app.config import Settings, load_settings
from app.infrastructure.database import check_database_health, create_db_engine


def create_app(
    *,
    settings: Settings | None = None,
    db_health_check: Callable[[], bool] | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_settings = settings or load_settings()

    if db_health_check is None:
        engine = create_db_engine(resolved_settings.database_url)

        def _default_health_check() -> bool:
            return check_database_health(engine)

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
