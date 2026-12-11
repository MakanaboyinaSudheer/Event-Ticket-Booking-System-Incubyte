"""Standardized API error envelope schemas (document 2, section 2.5)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Error payload details."""

    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorEnvelope(BaseModel):
    """Top-level error response envelope."""

    error: ErrorDetail
