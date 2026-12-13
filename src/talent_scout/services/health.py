"""Health and readiness evaluation service."""

from datetime import UTC, datetime

from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError
from talent_scout.models.health import (
    DependencyStatus,
    LivenessResponse,
    ReadinessResponse,
)
from talent_scout.persistence.checkpointer import open_checkpointer
from talent_scout.persistence.database import DatabaseManager
from talent_scout.persistence.redis_client import RedisManager


def get_liveness_status(settings: Settings) -> LivenessResponse:
    """Return process liveness metadata."""
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(UTC),
    )


async def get_readiness_status(settings: Settings) -> ReadinessResponse:
    """Return application readiness including checkpointer verification (no secret/path leaks)."""
    adzuna_configured = bool(settings.adzuna_app_id and settings.adzuna_app_key)

    checkpoint_status: DependencyStatus
    overall_status: str = "ready"
    try:
        async with open_checkpointer(settings):
            checkpoint_status = DependencyStatus(
                status="ok",
                detail=f"Checkpointer backend '{settings.checkpoint_backend}' is operational.",
            )
    except ExternalServiceError:
        overall_status = "degraded"
        checkpoint_status = DependencyStatus(
            status="error",
            detail="Configured checkpointer backend is unavailable.",
        )

    db_status: DependencyStatus
    if settings.database_url is None:
        db_status = DependencyStatus(
            status="not_configured",
            detail="DATABASE_URL not configured (using local SQLite default).",
        )
    else:
        db_mgr = DatabaseManager(settings)
        try:
            await db_mgr.verify_connectivity()
            db_status = DependencyStatus(
                status="ok",
                detail="Database connectivity verified.",
            )
        except ExternalServiceError:
            overall_status = "degraded"
            db_status = DependencyStatus(
                status="error",
                detail="Configured database is unavailable.",
            )
        finally:
            await db_mgr.dispose()

    redis_status: DependencyStatus
    if settings.redis_url is None:
        redis_status = DependencyStatus(
            status="not_configured",
            detail="REDIS_URL not configured.",
        )
    else:
        redis_mgr = RedisManager(settings)
        try:
            if await redis_mgr.ping():
                redis_status = DependencyStatus(
                    status="ok",
                    detail="Redis connectivity verified.",
                )
            else:
                overall_status = "degraded"
                redis_status = DependencyStatus(
                    status="error",
                    detail="Configured Redis instance is unreachable.",
                )
        finally:
            await redis_mgr.close()

    dependencies: dict[str, DependencyStatus] = {
        "checkpointer": checkpoint_status,
        "ollama": DependencyStatus(
            status="unverified",
            detail=(
                "Demo mock mode enabled."
                if settings.api_use_mock_dependencies
                else f"Configured for {settings.ollama_model}; live probe not run on readiness."
            ),
        ),
        "adzuna": DependencyStatus(
            status="unverified" if adzuna_configured else "not_configured",
            detail=(
                "Credentials present."
                if adzuna_configured
                else "ADZUNA_APP_ID / ADZUNA_APP_KEY not configured."
            ),
        ),
        "postgres": db_status,
        "redis": redis_status,
    }

    return ReadinessResponse(
        status="ready" if overall_status == "ready" else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        dependencies=dependencies,
        timestamp=datetime.now(UTC),
    )
