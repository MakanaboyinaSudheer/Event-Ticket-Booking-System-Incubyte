"""Structured logging and request ID helpers (NFR-07, document 2 section 2.11)."""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import UTC, datetime

_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
_EXTRA_LOG_FIELDS = ("request_id", "method", "path", "status", "duration_ms", "user_id")


def resolve_request_id(incoming: str | None) -> str:
    """Return the incoming X-Request-Id when valid, otherwise generate a UUID."""
    if incoming is not None:
        cleaned = incoming.strip()
        if _VALID_REQUEST_ID.match(cleaned):
            return cleaned
    return uuid.uuid4().hex


class JsonLogFormatter(logging.Formatter):
    """Emit structured JSON log lines for production observability."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in _EXTRA_LOG_FIELDS:
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        return json.dumps(payload)


def configure_logging(app_env: str, log_level: str) -> None:
    """Configure root logger formatting based on environment."""
    level = getattr(logging, log_level.upper(), logging.INFO)
    root = logging.getLogger()
    root.setLevel(level)

    # Avoid attaching duplicate stream handlers if tests or ASGI servers configured logging.
    if not root.handlers:
        handler = logging.StreamHandler()
        if app_env == "production":
            handler.setFormatter(JsonLogFormatter())
        else:
            handler.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
            )
        root.addHandler(handler)
