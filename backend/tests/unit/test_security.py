"""Security unit tests: bcrypt password hashing and clock-aware JWT expiry (TC-A11, TC-A12)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.domain.errors import UnauthenticatedError
from app.domain.records import UserRole
from app.security.passwords import hash_password, verify_password
from app.security.tokens import create_access_token, decode_access_token
from tests.support.fixed_clock import FixedClock

SECRET = "test-jwt-secret-key-with-at-least-32-bytes"


def test_password_is_stored_as_bcrypt_hash_and_verified() -> None:
    """TC-A11: stored hash is bcrypt, never plaintext, and verifies in constant time."""
    hashed = hash_password("secret123")

    assert hashed != "secret123"
    assert hashed.startswith("$2")
    assert verify_password("secret123", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_access_token_expires_using_injected_clock() -> None:
    """TC-A12: token is valid before TTL and fails with UNAUTHENTICATED once clock passes TTL."""
    clock = FixedClock(datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC))
    token = create_access_token(
        user_id=42,
        role=UserRole.USER,
        secret=SECRET,
        ttl_minutes=60,
        clock=clock,
    )

    payload = decode_access_token(token, secret=SECRET, clock=clock)
    assert payload.user_id == 42
    assert payload.role is UserRole.USER

    clock.advance(3599)
    assert decode_access_token(token, secret=SECRET, clock=clock).user_id == 42

    clock.advance(2)
    with pytest.raises(UnauthenticatedError):
        decode_access_token(token, secret=SECRET, clock=clock)


def test_malformed_or_tampered_token_is_rejected() -> None:
    """TC-A09 precursor: random strings or wrong secrets fail with UnauthenticatedError."""
    clock = FixedClock(datetime(2026, 12, 10, 10, 0, 0, tzinfo=UTC))
    token = create_access_token(
        user_id=7,
        role=UserRole.ADMIN,
        secret=SECRET,
        ttl_minutes=60,
        clock=clock,
    )

    with pytest.raises(UnauthenticatedError):
        decode_access_token("not-a-jwt-token", secret=SECRET, clock=clock)

    with pytest.raises(UnauthenticatedError):
        decode_access_token(token, secret="different-secret-key-32-bytes-long", clock=clock)
