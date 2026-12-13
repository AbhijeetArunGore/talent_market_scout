"""Unit tests for FastAPI startup, health endpoints, and error handling."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError
from talent_scout.main import create_app


def test_liveness_endpoint(client: TestClient) -> None:
    """GET /health/live returns process liveness metadata and correlation ID."""
    response = client.get("/health/live", headers={"X-Correlation-ID": "corr-123"})

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "corr-123"
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "Talent Market Scout"
    assert payload["version"] == "0.1.0"
    assert payload["environment"] == "test"
    assert "timestamp" in payload


def test_readiness_endpoint_honest_unconfigured_status(client: TestClient) -> None:
    """GET /health/ready reports unverified/not_configured for deferred dependencies."""
    response = client.get("/health/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    deps = payload["dependencies"]
    assert deps["ollama"]["status"] == "unverified"
    assert deps["adzuna"]["status"] == "not_configured"
    assert deps["postgres"]["status"] == "not_configured"
    assert deps["redis"]["status"] == "not_configured"


def test_domain_error_handler_returns_structured_error(test_settings: Settings) -> None:
    """Domain exceptions return standardized JSON error payloads."""
    app: FastAPI = create_app(settings=test_settings)

    @app.get("/_test/domain-error")
    async def trigger_domain_error() -> None:
        raise ExternalServiceError("Upstream timeout", details={"provider": "adzuna"})

    local_client = TestClient(app)
    response = local_client.get("/_test/domain-error", headers={"X-Correlation-ID": "err-456"})

    assert response.status_code == 502
    payload = response.json()
    assert payload["code"] == "external_service_error"
    assert payload["message"] == "Upstream timeout"
    assert payload["details"] == {"provider": "adzuna"}
    assert payload["correlation_id"] == "err-456"
