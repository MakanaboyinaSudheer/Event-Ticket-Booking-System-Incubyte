"""Authentication request and response schemas (FR-01, FR-02)."""

from __future__ import annotations

import re
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.domain.records import UserRole

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    """Payload for registering a new user account."""

    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name must not be empty.")
        return cleaned

    @field_validator("email")
    @classmethod
    def _validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class LoginRequest(BaseModel):
    """Payload for logging in with email and password."""

    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not _EMAIL_RE.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class UserResponse(BaseModel):
    """Public user representation (never includes password_hash)."""

    id: int
    name: str
    email: str
    role: UserRole
    created_at: datetime


class LoginResponse(BaseModel):
    """Login response containing the bearer token and user profile."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse
