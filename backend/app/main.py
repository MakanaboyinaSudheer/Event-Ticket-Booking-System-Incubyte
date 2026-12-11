"""Application entry point.

Builds the FastAPI application and registers middleware, routers, and static
SPA serving (document 2, section 2.1; document 5, section 5.4).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from redis import Redis
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.bookings import router as bookings_router
from app.api.errors import error_response, register_exception_handlers
from app.api.events import router as events_router
from app.api.ticketing import router as ticketing_router
from app.config import Settings, load_settings
from app.domain.clock import Clock, SystemClock
from app.infrastructure.database import (
    check_database_health,
    create_db_engine,
    create_session_factory,
)
from app.infrastructure.logging import configure_logging, resolve_request_id
from app.infrastructure.redis import create_redis_client
from app.services.ticketing_service import TicketingService

request_logger = logging.getLogger("app.request")

_SPA_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'"
)


def _resolve_static_dir(explicit: Path | str | None, settings: Settings) -> Path | None:
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(Path(explicit))
    elif settings.static_dir:
        candidates.append(Path(settings.static_dir))
    else:
        candidates.extend(
            [
                Path(__file__).resolve().parents[2] / "static",
                Path(__file__).resolve().parents[3] / "frontend" / "dist",
            ]
        )
    for candidate in candidates:
        if candidate.is_dir() and (candidate / "index.html").is_file():
            return candidate
    return None


def _build_health_check(
    db_health_check: Callable[[], bool] | None,
    owned_engine: Engine | None,
    session_factory: sessionmaker[Session],
) -> Callable[[], bool]:
    if db_health_check is not None:
        return db_health_check
    health_engine = (
        owned_engine if owned_engine is not None else session_factory.kw.get("bind")  # type: ignore[assignment]
    )

    def _default_health_check() -> bool:
        if health_engine is None:
            return False
        return check_database_health(health_engine)

    return _default_health_check


def _register_request_middleware(application: FastAPI) -> None:
    @application.middleware("http")
    async def request_context_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = resolve_request_id(request.headers.get("X-Request-Id"))
        request.state.request_id = req_id
        started = time.perf_counter()

        response = await call_next(request)

        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)
        response.headers["X-Request-Id"] = req_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # Swagger UI requires inline scripts/styles, so skip strict SPA CSP on /api/docs.
        if not request.url.path.startswith("/api/docs"):
            response.headers["Content-Security-Policy"] = _SPA_CSP

        user_id = getattr(request.state, "user_id", None)
        log_context = {
            "request_id": req_id,
            "method": request.method,
            "path": request.url.path,
            "status": response.status_code,
            "duration_ms": duration_ms,
            "user_id": user_id,
        }
        request_logger.info(
            "request_id=%s method=%s path=%s status=%s duration_ms=%s user_id=%s",
            req_id,
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            user_id,
            extra=log_context,
        )
        return response


def _register_spa_routes(application: FastAPI, static_root: Path) -> None:
    assets_dir = static_root / "assets"
    if assets_dir.is_dir():
        application.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    index_html = static_root / "index.html"
    resolved_root = static_root.resolve()

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> Response:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")
        candidate = (resolved_root / full_path).resolve()
        # Only serve static files strictly inside static_root to prevent path traversal (`..`).
        if full_path and candidate.is_file() and resolved_root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index_html)


def create_app(
    *,
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    clock: Clock | None = None,
    redis_client: Redis | None = None,
    db_health_check: Callable[[], bool] | None = None,
    static_dir: Path | str | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_settings = settings or load_settings()
    configure_logging(resolved_settings.app_env, resolved_settings.log_level)
    resolved_clock: Clock = clock or SystemClock()

    if session_factory is None:
        owned_engine: Engine | None = create_db_engine(resolved_settings.database_url)
        resolved_session_factory = create_session_factory(owned_engine)
    else:
        owned_engine = None
        resolved_session_factory = session_factory

    health_check_fn = _build_health_check(db_health_check, owned_engine, resolved_session_factory)

    if redis_client is None:
        owned_redis: Redis | None = create_redis_client(resolved_settings.redis_url)
        resolved_redis: Redis = owned_redis
    else:
        owned_redis = None
        resolved_redis = redis_client

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async def expire_reservations() -> None:
            while True:
                session = resolved_session_factory()
                try:
                    TicketingService(session=session, clock=resolved_clock).expire_holds()
                except Exception as exc:
                    session.rollback()
                    request_logger.exception(
                        "reservation expiry sweep failed: %s", type(exc).__name__
                    )
                finally:
                    session.close()
                await asyncio.sleep(60)

        expiry_task = asyncio.create_task(expire_reservations())
        try:
            yield
        finally:
            expiry_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await expiry_task
            if owned_redis is not None:
                with contextlib.suppress(Exception):
                    owned_redis.close()
            if owned_engine is not None:
                owned_engine.dispose()

    application = FastAPI(
        title="Event Ticket Booking System",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.session_factory = resolved_session_factory
    application.state.clock = resolved_clock
    application.state.redis_client = resolved_redis
    application.state.owned_engine = owned_engine
    application.state.owned_redis = owned_redis

    _register_request_middleware(application)
    register_exception_handlers(application)

    @application.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        code = "NOT_FOUND" if exc.status_code == 404 else "REQUEST_FAILED"
        return error_response(
            status_code=exc.status_code,
            code=code,
            message=str(exc.detail),
        )

    application.include_router(admin_router)
    application.include_router(auth_router)
    application.include_router(events_router)
    application.include_router(bookings_router)
    application.include_router(ticketing_router)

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

    resolved_static = _resolve_static_dir(static_dir, resolved_settings)
    if resolved_static is not None:
        _register_spa_routes(application, resolved_static)

    return application


app = create_app()
