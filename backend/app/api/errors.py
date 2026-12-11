"""HTTP error mapping for domain and validation exceptions (document 2, section 2.5)."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.domain.errors import (
    AlreadyCancelledError,
    DomainError,
    EventCodeExistsError,
    EventHasBookingsError,
    EventStartedError,
    ForbiddenError,
    IdempotencyConflictError,
    InvalidCredentialsError,
    InvalidPriceError,
    InvalidSeatCountError,
    InvalidTicketCountError,
    NotFoundError,
    RateLimitedError,
    RateLimiterUnavailableError,
    SeatInvariantError,
    SeatsBelowBookedError,
    SeatsInsufficientError,
    UnauthenticatedError,
    ValidationError,
)

logger = logging.getLogger(__name__)

_DOMAIN_ERROR_STATUS: dict[type[DomainError], int] = {
    ValidationError: status.HTTP_400_BAD_REQUEST,
    InvalidPriceError: status.HTTP_400_BAD_REQUEST,
    InvalidSeatCountError: status.HTTP_400_BAD_REQUEST,
    EventStartedError: status.HTTP_400_BAD_REQUEST,
    InvalidTicketCountError: status.HTTP_400_BAD_REQUEST,
    UnauthenticatedError: status.HTTP_401_UNAUTHORIZED,
    InvalidCredentialsError: status.HTTP_401_UNAUTHORIZED,
    ForbiddenError: status.HTTP_403_FORBIDDEN,
    NotFoundError: status.HTTP_404_NOT_FOUND,
    EventCodeExistsError: status.HTTP_409_CONFLICT,
    SeatsInsufficientError: status.HTTP_409_CONFLICT,
    AlreadyCancelledError: status.HTTP_409_CONFLICT,
    EventHasBookingsError: status.HTTP_409_CONFLICT,
    SeatsBelowBookedError: status.HTTP_409_CONFLICT,
    IdempotencyConflictError: status.HTTP_409_CONFLICT,
    RateLimitedError: status.HTTP_429_TOO_MANY_REQUESTS,
    RateLimiterUnavailableError: status.HTTP_503_SERVICE_UNAVAILABLE,
    SeatInvariantError: status.HTTP_500_INTERNAL_SERVER_ERROR,
}


def error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, object] | None = None,
) -> JSONResponse:
    """Build a JSONResponse matching the standard error envelope."""
    payload: dict[str, object] = {"code": code, "message": message}
    if details is not None:
        payload["details"] = details
    return JSONResponse(status_code=status_code, content={"error": payload})


def _format_error_loc(loc: object) -> str:
    if not isinstance(loc, (list, tuple)):
        return ""
    return ".".join(str(part) for part in loc if part != "body")


def register_exception_handlers(application: FastAPI) -> None:
    """Attach unified error handlers to the FastAPI application."""

    @application.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        # Exact type lookup prevents accidentally matching base classes before concrete errors.
        status_code = _DOMAIN_ERROR_STATUS.get(type(exc), status.HTTP_400_BAD_REQUEST)
        # Mask internal messages (such as SeatInvariantError) on 500 responses.
        message = (
            "An internal error occurred."
            if status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
            else exc.message
        )
        return error_response(
            status_code=status_code,
            code=exc.code,
            message=message,
            details=exc.details,
        )

    @application.exception_handler(RequestValidationError)
    async def handle_request_validation(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        fields = [_format_error_loc(err.get("loc", ())) for err in errors]
        first_msg = errors[0].get("msg", "Invalid request input.") if errors else "Invalid input."
        return error_response(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="VALIDATION_ERROR",
            message=str(first_msg),
            details={"fields": fields, "errors": [str(err.get("msg", "")) for err in errors]},
        )

    @application.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.exception("Unhandled error for request_id=%s: %s", request_id, exc)
        return error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_ERROR",
            message="An internal error occurred.",
        )
