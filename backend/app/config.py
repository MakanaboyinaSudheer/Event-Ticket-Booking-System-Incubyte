"""Application configuration with fail-fast startup validation (NFR-08, document 2 section 2.8)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, cast

_UNSET = object()

AppEnv = Literal["development", "test", "production"]
_VALID_APP_ENVS: tuple[str, ...] = ("development", "test", "production")
_VALID_LOG_LEVELS: tuple[str, ...] = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


class ConfigurationError(RuntimeError):
    """Raised when required configuration is missing or invalid."""


@dataclass(frozen=True, slots=True)
class Settings:
    """Validated runtime settings for the backend service."""

    app_env: AppEnv
    database_url: str
    redis_url: str
    jwt_secret: str
    jwt_ttl_minutes: int = 60
    log_level: str = "INFO"
    port: int = 8000
    seed_admin_email: str | None = None
    seed_admin_password: str | None = None
    test_database_url: str | None = None
    auth_rate_limit_per_minute: int = 30
    auth_rate_limit_fail_closed: bool = False
    enable_demo_seed: bool = False
    static_dir: str | None = None
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None


def find_default_env_file() -> Path | None:
    """Locate `.env` in the current working directory or its parent repository root."""
    for candidate in (Path(".env"), Path("..") / ".env"):
        if candidate.is_file():
            return candidate
    return None


def _parse_env_file(env_file: Path) -> dict[str, str]:
    """Parse key=value pairs from a dotenv file without mutating os.environ."""
    parsed: dict[str, str] = {}
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        parsed[key] = value
    return parsed


def _require_non_empty(source: Mapping[str, str], name: str) -> str:
    value = source.get(name)
    if value is None or not value.strip():
        raise ConfigurationError(f"Missing required setting: {name}")
    return value.strip()


def _parse_positive_int(source: Mapping[str, str], name: str, default: int) -> int:
    raw = source.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        parsed = int(raw.strip())
    except ValueError as exc:
        raise ConfigurationError(f"Invalid integer setting {name}: {raw!r}") from exc
    if parsed <= 0:
        raise ConfigurationError(f"Setting {name} must be greater than zero.")
    return parsed


def _parse_bool(source: Mapping[str, str], name: str, default: bool) -> bool:
    raw = source.get(name)
    if raw is None or not raw.strip():
        return default
    lowered = raw.strip().lower()
    if lowered in {"1", "true", "yes", "on"}:
        return True
    if lowered in {"0", "false", "no", "off"}:
        return False
    raise ConfigurationError(f"Invalid boolean setting {name}: {raw!r}")


def load_settings(
    *,
    environ: Mapping[str, str] | None = None,
    env_file: str | Path | object | None = _UNSET,
) -> Settings:
    """Load and validate configuration from environment variables and optional `.env` file."""
    merged: dict[str, str] = {}
    resolved_env_file: Path | None
    if env_file is _UNSET:
        resolved_env_file = find_default_env_file()
    elif env_file is None:
        resolved_env_file = None
    elif isinstance(env_file, (str, Path)):
        resolved_env_file = Path(env_file)
    else:
        raise TypeError("env_file must be a path string, Path, or None.")

    if resolved_env_file is not None and resolved_env_file.is_file():
        merged.update(_parse_env_file(resolved_env_file))

    env_source = os.environ if environ is None else environ
    merged.update(env_source)

    app_env_raw = _require_non_empty(merged, "APP_ENV")
    if app_env_raw not in _VALID_APP_ENVS:
        raise ConfigurationError(
            f"Invalid APP_ENV: {app_env_raw!r}. Expected one of {_VALID_APP_ENVS}."
        )
    app_env = cast(AppEnv, app_env_raw)

    database_url = _require_non_empty(merged, "DATABASE_URL")
    redis_url = _require_non_empty(merged, "REDIS_URL")
    jwt_secret = _require_non_empty(merged, "JWT_SECRET")

    # Reject short or placeholder secrets in production so forged JWTs are infeasible.
    if app_env == "production" and (
        len(jwt_secret.encode("utf-8")) < 32 or "change-me" in jwt_secret.lower()
    ):
        raise ConfigurationError(
            "JWT_SECRET must be at least 32 bytes and not a placeholder in production."
        )

    jwt_ttl_minutes = _parse_positive_int(merged, "JWT_TTL_MINUTES", default=60)
    port = _parse_positive_int(merged, "PORT", default=8000)
    auth_rate_limit = _parse_positive_int(merged, "AUTH_RATE_LIMIT_PER_MINUTE", default=30)
    auth_fail_closed = _parse_bool(
        merged,
        "AUTH_RATE_LIMIT_FAIL_CLOSED",
        default=(app_env == "production"),
    )
    enable_demo_seed = _parse_bool(
        merged,
        "ENABLE_DEMO_SEED",
        default=(app_env != "production"),
    )

    log_level = merged.get("LOG_LEVEL", "INFO").strip().upper() or "INFO"
    if log_level not in _VALID_LOG_LEVELS:
        raise ConfigurationError(
            f"Invalid LOG_LEVEL: {log_level!r}. Expected one of {_VALID_LOG_LEVELS}."
        )

    seed_admin_email = merged.get("SEED_ADMIN_EMAIL")
    seed_admin_password = merged.get("SEED_ADMIN_PASSWORD")
    test_database_url = merged.get("TEST_DATABASE_URL")
    static_dir = merged.get("STATIC_DIR")
    razorpay_key_id = merged.get("RAZORPAY_KEY_ID")
    razorpay_key_secret = merged.get("RAZORPAY_KEY_SECRET")
    razorpay_webhook_secret = merged.get("RAZORPAY_WEBHOOK_SECRET")

    return Settings(
        app_env=app_env,
        database_url=database_url,
        redis_url=redis_url,
        jwt_secret=jwt_secret,
        jwt_ttl_minutes=jwt_ttl_minutes,
        log_level=log_level,
        port=port,
        seed_admin_email=seed_admin_email.strip() if seed_admin_email else None,
        # Preserve exact password characters in case an operator chose leading/trailing spaces.
        seed_admin_password=seed_admin_password if seed_admin_password else None,
        test_database_url=test_database_url.strip() if test_database_url else None,
        auth_rate_limit_per_minute=auth_rate_limit,
        auth_rate_limit_fail_closed=auth_fail_closed,
        enable_demo_seed=enable_demo_seed,
        static_dir=static_dir.strip() if static_dir else None,
        razorpay_key_id=razorpay_key_id.strip() if razorpay_key_id else None,
        razorpay_key_secret=razorpay_key_secret if razorpay_key_secret else None,
        razorpay_webhook_secret=razorpay_webhook_secret if razorpay_webhook_secret else None,
    )
