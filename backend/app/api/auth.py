"""Authentication API endpoints (FR-01, FR-02, FR-03)."""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.api.dependencies import (
    ACCESS_TOKEN_COOKIE,
    CSRF_COOKIE,
    AdminUserDep,
    ClockDep,
    CurrentUserDep,
    RedisDep,
    SessionDep,
    SettingsDep,
    verify_csrf_if_cookie_session,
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
def login(
    payload: LoginRequest,
    response: Response,
    settings: SettingsDep,
    service: AuthServiceDep,
) -> LoginResponse:
    """Authenticate with email and password, setting HttpOnly auth + CSRF cookies."""
    result = service.login(email=payload.email, password=payload.password)
    is_prod = settings.app_env == "production"
    max_age = settings.jwt_ttl_minutes * 60

    # access_token is HttpOnly so XSS cannot steal the JWT; csrf_token is JS-readable
    # so the SPA can mirror it into the X-CSRF-Token header (double-submit pattern).
    response.set_cookie(
        key=ACCESS_TOKEN_COOKIE,
        value=result.access_token,
        httponly=True,
        secure=is_prod,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE,
        value=secrets.token_urlsafe(32),
        httponly=False,
        secure=is_prod,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    return LoginResponse(
        access_token=result.access_token,
        token_type="bearer",
        user=_to_user_response(result.user),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(verify_csrf_if_cookie_session)],
)
def logout(response: Response, settings: SettingsDep) -> dict[str, str]:
    """Clear authentication and CSRF cookies."""
    is_prod = settings.app_env == "production"
    response.delete_cookie(
        key=ACCESS_TOKEN_COOKIE,
        path="/",
        httponly=True,
        secure=is_prod,
        samesite="lax",
    )
    response.delete_cookie(
        key=CSRF_COOKIE,
        path="/",
        httponly=False,
        secure=is_prod,
        samesite="lax",
    )
    return {"status": "ok"}


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_me(current_user: CurrentUserDep) -> UserResponse:
    """Return the authenticated user's profile."""
    return _to_user_response(current_user)


@router.get("/admin-check", response_model=UserResponse, status_code=status.HTTP_200_OK)
def admin_check(admin_user: AdminUserDep) -> UserResponse:
    """Verify administrator authorization."""
    return _to_user_response(admin_user)
