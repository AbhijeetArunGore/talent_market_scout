"""Unit tests for structured logging redaction."""

from talent_scout.observability.logging import redact_sensitive_fields


def test_redact_sensitive_fields() -> None:
    """Ensure secret-bearing keys are redacted before log emission."""
    event = {
        "event": "config_loaded",
        "adzuna_app_key": "super-secret-key",
        "database_url": "postgresql://user:pass@localhost/db",
        "ollama_model": "llama3.2",
    }

    sanitized = redact_sensitive_fields(None, "info", event)

    assert sanitized["adzuna_app_key"] == "[REDACTED]"
    assert sanitized["database_url"] == "[REDACTED]"
    assert sanitized["ollama_model"] == "llama3.2"
