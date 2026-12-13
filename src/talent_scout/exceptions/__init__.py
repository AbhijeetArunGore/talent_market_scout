"""Shared application exceptions."""

from typing import Any


class TalentScoutError(Exception):
    """Base exception for all domain and application errors."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "internal_error",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class ConfigurationError(TalentScoutError):
    """Raised when required application configuration is invalid or missing."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="configuration_error",
            status_code=500,
            details=details,
        )


class ValidationError(TalentScoutError):
    """Raised when domain input or payload validation fails."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="validation_error",
            status_code=422,
            details=details,
        )


class ExternalServiceError(TalentScoutError):
    """Raised when an external integration fails or is unavailable."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="external_service_error",
            status_code=502,
            details=details,
        )
