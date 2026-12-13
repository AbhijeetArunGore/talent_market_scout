"""Health and error response schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class LivenessResponse(BaseModel):
    """Response model for process liveness checks."""

    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    timestamp: datetime


class DependencyStatus(BaseModel):
    """Status of an external or planned dependency."""

    status: Literal["not_configured", "unverified", "ok", "error"]
    detail: str


class ReadinessResponse(BaseModel):
    """Response model for application readiness checks."""

    status: Literal["ready", "degraded"]
    service: str
    version: str
    environment: str
    dependencies: dict[str, DependencyStatus] = Field(default_factory=dict)
    timestamp: datetime


class ErrorResponse(BaseModel):
    """Standardized API error payload."""

    code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)
    correlation_id: str | None = None
