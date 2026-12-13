"""Shared Pytest fixtures for Talent Market Scout."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from talent_scout.config.settings import Settings
from talent_scout.main import create_app


@pytest.fixture
def anyio_backend() -> str:
    """Run anyio async tests on asyncio backend."""
    return "asyncio"


@pytest.fixture
def test_settings() -> Settings:
    """Return isolated Settings instance that does not depend on local .env."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_name="Talent Market Scout",
        app_env="test",
        app_version="0.1.0",
        debug=False,
        log_level="WARNING",
        api_host="127.0.0.1",
        api_port=8000,
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    """Create an isolated FastAPI app for testing."""
    return create_app(settings=test_settings)


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """Return a FastAPI TestClient."""
    return TestClient(app)
