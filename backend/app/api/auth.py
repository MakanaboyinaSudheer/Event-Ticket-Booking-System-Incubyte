"""Authentication API endpoints (FR-01, FR-02, FR-03)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, status

from app.api.dependencies import (
    AdminUserDep,
    ClockDep,
    CurrentUserDep,
    RedisDep,
    SessionDep,
    SettingsDep,
)
from app.domain.records import UserRecord
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, LoginResponse, RegisterRequest, UserResponse
from app.security.rate_limit import enforce_rate_limit
from app.services.auth_service import AuthService


def _check_auth_rate_limit(
    request: Request,
    settings: SettingsDep,
    redis_client: RedisDep,
) -> None:
    client_ip = request.client.host if request.client is not None else "unknown"
    enforce_rate_limit(
        redis_client=redis_client,
        key_prefix="auth",
        client_ip=client_ip,
        limit_per_minute=settings.auth_rate_limit_per_minute,
        fail_closed=settings.auth_rate_limit_fail_closed,
    )


router = APIRouter(
    prefix="/api/auth",
    tags=["auth"],
    dependencies=[Depends(_check_auth_rate_limit)],
)


def _build_auth_service(
    session: SessionDep,
    settings: SettingsDep,
    clock: ClockDep,
) -> AuthService:
    return AuthService(
        user_repo=UserRepository(session),
        session=session,
        settings=settings,
        clock=clock,
    )


AuthServiceDep = Annotated[AuthService, Depends(_build_auth_service)]


def _to_user_response(user: UserRecord) -> UserResponse:
    return UserResponse(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        created_at=user.created_at,
    )


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, service: AuthServiceDep) -> UserResponse:
    """Register a new standard user account."""
    user = service.register(name=payload.name, email=payload.email, password=payload.password)
    return _to_user_response(user)


@router.post("/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
def login(payload: LoginRequest, service: AuthServiceDep) -> LoginResponse:
    """Authenticate with email and password to receive a JWT access token."""
    result = service.login(email=payload.email, password=payload.password)
    return LoginResponse(
        access_token=result.access_token,
        token_type="bearer",
        user=_to_user_response(result.user),
    )


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_me(current_user: CurrentUserDep) -> UserResponse:
    """Return the authenticated user's profile."""
    return _to_user_response(current_user)


@router.get("/admin-check", response_model=UserResponse, status_code=status.HTTP_200_OK)
def admin_check(admin_user: AdminUserDep) -> UserResponse:
    """Verify administrator authorization."""
    return _to_user_response(admin_user)
