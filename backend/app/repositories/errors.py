"""Repository-level persistence exceptions."""

from __future__ import annotations


class DuplicateEmailError(Exception):
    """Raised when attempting to create a user with an already-registered email."""


class DuplicateEventCodeError(Exception):
    """Raised when attempting to store a duplicate event_code."""
