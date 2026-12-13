"""Shared Pydantic models for Talent Market Scout."""

from talent_scout.models.health import (
    DependencyStatus,
    ErrorResponse,
    LivenessResponse,
    ReadinessResponse,
)

__all__ = [
    "DependencyStatus",
    "ErrorResponse",
    "LivenessResponse",
    "ReadinessResponse",
]
