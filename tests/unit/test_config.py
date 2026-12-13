"""Unit tests for configuration loading, defaults, and validation."""

import pytest
from pydantic import ValidationError

from talent_scout.config.settings import Settings


def test_settings_defaults() -> None:
    """Verify default configuration values load without external credentials."""
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.app_name == "Talent Market Scout"
    assert settings.app_env == "development"
    assert settings.app_version == "0.1.0"
    assert settings.debug is False
    assert settings.log_level == "INFO"
    assert settings.api_host == "127.0.0.1"
    assert settings.api_port == 8000
    assert settings.llm_provider == "ollama"
    assert settings.ollama_base_url == "http://localhost:11434"
    assert settings.ollama_model == "llama3.2"
    assert settings.ollama_timeout == 60.0
    assert settings.adzuna_country == "in"
    assert settings.adzuna_app_id is None
    assert settings.adzuna_app_key is None


def test_settings_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify environment variables override defaults and normalize values."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    monkeypatch.setenv("API_PORT", "9000")
    monkeypatch.setenv("ADZUNA_COUNTRY", "GB")
    monkeypatch.setenv("ADZUNA_APP_ID", "demo-id")
    monkeypatch.setenv("ADZUNA_APP_KEY", "demo-secret")

    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.app_env == "production"
    assert settings.log_level == "DEBUG"
    assert settings.api_port == 9000
    assert settings.adzuna_country == "gb"
    assert settings.adzuna_app_id is not None
    assert settings.adzuna_app_id.get_secret_value() == "demo-id"
    assert settings.adzuna_app_key is not None
    assert settings.adzuna_app_key.get_secret_value() == "demo-secret"
    assert "demo-secret" not in repr(settings)


def test_settings_invalid_log_level() -> None:
    """Reject unsupported log levels."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="VERBOSE")  # type: ignore[call-arg]


def test_settings_invalid_port() -> None:
    """Reject out-of-range API port numbers."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, api_port=70000)  # type: ignore[call-arg]


def test_settings_invalid_country_code() -> None:
    """Reject non-alpha or wrong-length Adzuna country codes."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, adzuna_country="12")  # type: ignore[call-arg]
