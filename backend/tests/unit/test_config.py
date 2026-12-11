"""Configuration loading and fail-fast validation tests (NFR-08, TC-U02)."""

import pytest

from app.config import ConfigurationError, load_settings


def _valid_env() -> dict[str, str]:
    return {
        "APP_ENV": "test",
        "DATABASE_URL": "mysql+pymysql://app:secret@127.0.0.1:3306/tickets_test",
        "REDIS_URL": "redis://127.0.0.1:6379/1",
        "JWT_SECRET": "a-very-long-random-secret-key-for-testing-purposes",
    }


def test_loads_valid_configuration_with_defaults() -> None:
    settings = load_settings(environ=_valid_env(), env_file=None)

    assert settings.app_env == "test"
    assert settings.database_url == "mysql+pymysql://app:secret@127.0.0.1:3306/tickets_test"
    assert settings.redis_url == "redis://127.0.0.1:6379/1"
    assert settings.jwt_secret == "a-very-long-random-secret-key-for-testing-purposes"
    assert settings.jwt_ttl_minutes == 60
    assert settings.log_level == "INFO"
    assert settings.port == 8000


@pytest.mark.parametrize("missing_key", ["APP_ENV", "DATABASE_URL", "REDIS_URL", "JWT_SECRET"])
def test_missing_required_setting_fails_fast_and_names_variable(missing_key: str) -> None:
    env = _valid_env()
    del env[missing_key]

    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(environ=env, env_file=None)

    assert missing_key in str(exc_info.value)


@pytest.mark.parametrize("blank_key", ["DATABASE_URL", "REDIS_URL", "JWT_SECRET"])
def test_blank_required_setting_is_rejected(blank_key: str) -> None:
    env = _valid_env()
    env[blank_key] = "   "

    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(environ=env, env_file=None)

    assert blank_key in str(exc_info.value)


def test_rejects_unknown_app_env() -> None:
    env = _valid_env()
    env["APP_ENV"] = "staging"

    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(environ=env, env_file=None)

    assert "APP_ENV" in str(exc_info.value)


def test_rejects_non_positive_jwt_ttl() -> None:
    env = _valid_env()
    env["JWT_TTL_MINUTES"] = "0"

    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(environ=env, env_file=None)

    assert "JWT_TTL_MINUTES" in str(exc_info.value)
