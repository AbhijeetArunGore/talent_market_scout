"""Unit tests for Phase 8 Database and Redis readiness probes in services/health.py."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError
from talent_scout.main import create_app


def _settings_with_infra(
    *,
    db_url: str | None = None,
    redis_url: str | None = None,
) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="memory",
        database_url=SecretStr(db_url) if db_url else None,
        redis_url=SecretStr(redis_url) if redis_url else None,
    )


def test_health_ready_postgres_and_redis_reachable() -> None:
    """Configured DB and Redis report 'ok' when connectivity probes succeed."""
    settings = _settings_with_infra(
        db_url="sqlite+aiosqlite:///:memory:",
        redis_url="redis://:redissecret@redis.local:6379/0",
    )
    app = create_app(settings=settings)

    with (
        patch(
            "talent_scout.services.health.DatabaseManager.verify_connectivity",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "talent_scout.services.health.DatabaseManager.dispose",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "talent_scout.services.health.RedisManager.ping",
            new=AsyncMock(return_value=True),
        ),
        patch(
            "talent_scout.services.health.RedisManager.close",
            new=AsyncMock(return_value=None),
        ),
        TestClient(app) as client,
    ):
        resp = client.get("/health/ready")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["dependencies"]["postgres"]["status"] == "ok"
    assert body["dependencies"]["redis"]["status"] == "ok"
    assert "redissecret" not in resp.text


@pytest.mark.parametrize(
    ("db_exc", "redis_ok", "expected_pg", "expected_redis"),
    [
        (ExternalServiceError("DB unreachable"), True, "error", "ok"),
        (ExternalServiceError("DB connection timeout"), True, "error", "ok"),
        (None, False, "ok", "error"),
    ],
)
def test_health_ready_degraded_when_db_or_redis_unreachable(
    db_exc: Exception | None,
    redis_ok: bool,
    expected_pg: str,
    expected_redis: str,
) -> None:
    """Readiness reports 'degraded' when configured DB or Redis fails or times out."""
    settings = _settings_with_infra(
        db_url="sqlite+aiosqlite:///:memory:",
        redis_url="redis://:redissecret@redis.local:6379/0",
    )
    app = create_app(settings=settings)

    verify_mock = (
        AsyncMock(side_effect=db_exc) if db_exc is not None else AsyncMock(return_value=None)
    )
    with (
        patch(
            "talent_scout.services.health.DatabaseManager.verify_connectivity",
            new=verify_mock,
        ),
        patch(
            "talent_scout.services.health.DatabaseManager.dispose",
            new=AsyncMock(return_value=None),
        ),
        patch(
            "talent_scout.services.health.RedisManager.ping",
            new=AsyncMock(return_value=redis_ok),
        ),
        patch(
            "talent_scout.services.health.RedisManager.close",
            new=AsyncMock(return_value=None),
        ),
        TestClient(app) as client,
    ):
        resp = client.get("/health/ready")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["dependencies"]["postgres"]["status"] == expected_pg
    assert body["dependencies"]["redis"]["status"] == expected_redis
    assert "redissecret" not in resp.text


def test_health_ready_unconfigured_services() -> None:
    """Unconfigured DB and Redis report 'not_configured' without failing readiness."""
    settings = _settings_with_infra(db_url=None, redis_url=None)
    app = create_app(settings=settings)

    with TestClient(app) as client:
        resp = client.get("/health/ready")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready"
    assert body["dependencies"]["postgres"]["status"] == "not_configured"
    assert body["dependencies"]["redis"]["status"] == "not_configured"
