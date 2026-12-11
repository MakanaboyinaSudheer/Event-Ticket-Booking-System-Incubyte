"""FastAPI dependencies for database sessions, settings, clock, and authentication."""

from __future__ import annotations

import hmac
from collections.abc import Iterator
from typing import Annotated

from fastapi import Cookie, Depends, Header, Request
from redis import Redis
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.domain.clock import Clock
from app.domain.errors import ForbiddenError, UnauthenticatedError
from app.domain.records import UserRecord, UserRole
from app.repositories.user_repository import UserRepository
from app.security.tokens import decode_access_token

ACCESS_TOKEN_COOKIE = "access_token"
CSRF_COOKIE = "csrf_token"
CSRF_HEADER = "X-CSRF-Token"
_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def get_settings(request: Request) -> Settings:
    """Return validated application settings stored on app.state."""
    return request.app.state.settings  # type: ignore[no-any-return]


def get_clock(request: Request) -> Clock:
    """Return the configured Clock instance."""
    return request.app.state.clock  # type: ignore[no-any-return]


def get_db_session(request: Request) -> Iterator[Session]:
    """Yield a SQLAlchemy Session per request and ensure cleanup."""
    factory: sessionmaker[Session] = request.app.state.session_factory
    session = factory()
    try:
        yield session
    finally:
        session.close()


def get_redis_client(request: Request) -> Redis | None:
    """Return the configured Redis client, if available."""
    return getattr(request.app.state, "redis_client", None)


SettingsDep = Annotated[Settings, Depends(get_settings)]
ClockDep = Annotated[Clock, Depends(get_clock)]
SessionDep = Annotated[Session, Depends(get_db_session)]
RedisDep = Annotated[Redis | None, Depends(get_redis_client)]


def _parse_bearer_token(authorization: str) -> str | None:
    """Return the stripped token when header uses Bearer scheme, or None if invalid/empty."""
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def verify_csrf_for_cookie(request: Request) -> None:
    """Enforce double-submit CSRF validation on cookie-authenticated mutations."""
    csrf_cookie = request.cookies.get(CSRF_COOKIE)
    csrf_header = request.headers.get(CSRF_HEADER)
    # Use constant-time comparison so CSRF tokens cannot be probed byte-by-byte.
    if (
        not csrf_cookie
        or not csrf_cookie.strip()
        or not csrf_header
        or not csrf_header.strip()
        or not hmac.compare_digest(csrf_cookie, csrf_header)
    ):
        raise ForbiddenError("CSRF token missing or invalid.")


def verify_csrf_if_cookie_session(request: Request) -> None:
    """Protect cookie-backed logout requests against CSRF without blocking Bearer callers."""
    auth_header = request.headers.get("Authorization")
    has_bearer_header = bool(auth_header and _parse_bearer_token(auth_header))
    if not has_bearer_header and (
        ACCESS_TOKEN_COOKIE in request.cookies or CSRF_COOKIE in request.cookies
    ):
        verify_csrf_for_cookie(request)


def get_current_user(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    authorization: Annotated[str | None, Header()] = None,
    access_token_cookie: Annotated[str | None, Cookie(alias=ACCESS_TOKEN_COOKIE)] = None,
) -> UserRecord:
    """Authenticate via Authorization Bearer header or HttpOnly access_token cookie."""
    used_cookie = False
    if authorization:
        parsed_token = _parse_bearer_token(authorization)
        if parsed_token is None:
            raise UnauthenticatedError("Invalid authorization header.")
        raw_token = parsed_token
    elif access_token_cookie:
        raw_token = access_token_cookie.strip()
        used_cookie = True
    else:
        raise UnauthenticatedError("Authentication token is required.")

    # Browsers attach cookies automatically across sites, so cookie-backed mutations require CSRF;
    # explicit Authorization: Bearer headers are immune to simple cross-site cookie attacks.
    if used_cookie and request.method.upper() in _UNSAFE_METHODS:
        verify_csrf_for_cookie(request)

    payload = decode_access_token(raw_token, secret=settings.jwt_secret, clock=clock)
    user = UserRepository(session).get_by_id(payload.user_id)
    if user is None:
        raise UnauthenticatedError("Authenticated user no longer exists.")

    request.state.user_id = user.id
    return user


CurrentUserDep = Annotated[UserRecord, Depends(get_current_user)]


def require_admin(current_user: CurrentUserDep) -> UserRecord:
    """Enforce that the authenticated user has the admin role."""
    if current_user.role is not UserRole.ADMIN:
        raise ForbiddenError("Administrator privileges are required.")
    return current_user


AdminUserDep = Annotated[UserRecord, Depends(require_admin)]
