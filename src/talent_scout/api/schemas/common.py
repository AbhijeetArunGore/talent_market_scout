"""Common API error and metadata schemas."""

from typing import Any

from pydantic import BaseModel, Field


class ApiErrorResponse(BaseModel):
    """Standardized API error payload."""

    code: str
    message: str
    correlation_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    field_errors: list[dict[str, str]] = Field(default_factory=list)
    retryable: bool = False
