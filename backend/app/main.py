"""Application entry point.

Builds the FastAPI application and registers routes. Business rules live in
``app.domain``; this module only wires the HTTP layer (document 2, section 2.1).
"""

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    application = FastAPI(
        title="Event Ticket Booking System",
        version="0.1.0",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
    )

    @application.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        """Liveness check. Database check is added in phase P2."""
        return {"status": "ok"}

    return application


app = create_app()
