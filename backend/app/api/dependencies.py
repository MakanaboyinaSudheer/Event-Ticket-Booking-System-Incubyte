"""FastAPI dependencies for database sessions, settings, clock, and authentication."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, Request
from redis import Redis
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.domain.clock import Clock
from app.domain.errors import ForbiddenError, UnauthenticatedError
from app.domain.records import UserRecord, UserRole
from app.repositories.user_repository import UserRepository
from app.security.tokens import decode_access_token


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


def get_current_user(
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
    authorization: Annotated[str | None, Header()] = None,
) -> UserRecord:
    """Decode Bearer JWT and load the authenticated user."""
    if not authorization:
        raise UnauthenticatedError("Authentication token is required.")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise UnauthenticatedError("Invalid authorization header.")

    payload = decode_access_token(token.strip(), secret=settings.jwt_secret, clock=clock)
    user = UserRepository(session).get_by_id(payload.user_id)
    if user is None:
        raise UnauthenticatedError("Authenticated user no longer exists.")
    return user


CurrentUserDep = Annotated[UserRecord, Depends(get_current_user)]


def require_admin(current_user: CurrentUserDep) -> UserRecord:
    """Enforce that the authenticated user has the admin role."""
    if current_user.role is not UserRole.ADMIN:
        raise ForbiddenError("Administrator privileges are required.")
    return current_user


AdminUserDep = Annotated[UserRecord, Depends(require_admin)]
