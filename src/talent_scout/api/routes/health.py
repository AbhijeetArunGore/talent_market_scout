"""Health check endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends

from talent_scout.config.settings import Settings, get_settings
from talent_scout.models.health import LivenessResponse, ReadinessResponse
from talent_scout.services.health import get_liveness_status, get_readiness_status

router = APIRouter(prefix="/health", tags=["Health"])
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.get("/live", response_model=LivenessResponse, summary="Process liveness check")
async def liveness(settings: SettingsDep) -> LivenessResponse:
    """Confirm that the API process is running."""
    return get_liveness_status(settings)


@router.get("/ready", response_model=ReadinessResponse, summary="Application readiness check")
async def readiness(settings: SettingsDep) -> ReadinessResponse:
    """Report application readiness and dependency verification status."""
    return await get_readiness_status(settings)
