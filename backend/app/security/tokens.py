"""HS256 JWT token creation and clock-aware verification (ADR-006, NFR-02, NFR-06)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

import jwt

from app.domain.clock import Clock
from app.domain.errors import UnauthenticatedError
from app.domain.records import UserRole

ALGORITHM = "HS256"


@dataclass(frozen=True, slots=True)
class TokenPayload:
    """Verified claims extracted from an access token."""

    user_id: int
    role: UserRole


def create_access_token(
    *,
    user_id: int,
    role: UserRole,
    secret: str,
    ttl_minutes: int,
    clock: Clock,
) -> str:
    """Issue a signed JWT access token bound to the provided clock."""
    now = clock.now()
    expires_at = now + timedelta(minutes=ttl_minutes)
    claims = {
        "sub": str(user_id),
        "role": role.value,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(claims, secret, algorithm=ALGORITHM)


def decode_access_token(token: str, *, secret: str, clock: Clock) -> TokenPayload:
    """Verify signature and expiration against the injected clock."""
    try:
        # Disable PyJWT's built-in wall-clock expiration check so expiry is checked against the
        # injected Clock below; `exp` is still required and strictly verified right after decode.
        decoded = jwt.decode(
            token,
            secret,
            algorithms=[ALGORITHM],
            options={"verify_exp": False, "require": ["sub", "role", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise UnauthenticatedError("Authentication token is invalid.") from exc

    exp = decoded.get("exp")
    if (
        isinstance(exp, bool)
        or not isinstance(exp, (int, float))
        or int(clock.now().timestamp()) >= int(exp)
    ):
        raise UnauthenticatedError("Authentication token has expired.")

    sub = decoded.get("sub")
    role_raw = decoded.get("role")
    try:
        user_id = int(str(sub))
        role = UserRole(str(role_raw))
    except (TypeError, ValueError) as exc:
        raise UnauthenticatedError("Authentication token is malformed.") from exc

    return TokenPayload(user_id=user_id, role=role)
