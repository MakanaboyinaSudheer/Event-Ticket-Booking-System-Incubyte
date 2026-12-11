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


def test_production_requires_strong_jwt_secret_and_sets_safe_security_defaults() -> None:
    weak_env = _valid_env()
    weak_env["APP_ENV"] = "production"
    weak_env["JWT_SECRET"] = "too-short-secret"

    with pytest.raises(ConfigurationError) as exc_info:
        load_settings(environ=weak_env, env_file=None)
    assert "JWT_SECRET" in str(exc_info.value)

    placeholder_env = _valid_env()
    placeholder_env["APP_ENV"] = "production"
    placeholder_env["JWT_SECRET"] = "change-me-to-a-long-random-value-0123456789"
    with pytest.raises(ConfigurationError):
        load_settings(environ=placeholder_env, env_file=None)

    prod_env = _valid_env()
    prod_env["APP_ENV"] = "production"
    prod_settings = load_settings(environ=prod_env, env_file=None)
    assert prod_settings.enable_demo_seed is False
    assert prod_settings.auth_rate_limit_fail_closed is True

    dev_env = _valid_env()
    dev_env["APP_ENV"] = "development"
    dev_settings = load_settings(environ=dev_env, env_file=None)
    assert dev_settings.enable_demo_seed is True
    assert dev_settings.auth_rate_limit_fail_closed is False

    override_env = dict(prod_env)
    override_env["ENABLE_DEMO_SEED"] = "true"
    override_env["AUTH_RATE_LIMIT_FAIL_CLOSED"] = "false"
    overridden = load_settings(environ=override_env, env_file=None)
    assert overridden.enable_demo_seed is True
    assert overridden.auth_rate_limit_fail_closed is False
