"""Job provider exceptions."""

from typing import Any

from talent_scout.exceptions import ExternalServiceError


class JobProviderError(ExternalServiceError):
    """Base exception for job provider failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "job_provider_error",
        status_code: int = 502,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.code = code
        self.status_code = status_code


class ProviderAuthError(JobProviderError):
    """Raised when provider authentication fails (HTTP 401/403)."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="provider_auth_error",
            status_code=502,
            details=details,
        )


class ProviderRateLimitError(JobProviderError):
    """Raised when provider rate limits requests (HTTP 429)."""

    def __init__(
        self,
        message: str,
        *,
        retry_after: float | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        merged_details = dict(details or {})
        if retry_after is not None:
            merged_details["retry_after"] = retry_after
        super().__init__(
            message,
            code="provider_rate_limit_error",
            status_code=429,
            details=merged_details,
        )
        self.retry_after = retry_after


class ProviderTimeoutError(JobProviderError):
    """Raised when a provider HTTP request times out."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="provider_timeout_error",
            status_code=504,
            details=details,
        )


class ProviderResponseError(JobProviderError):
    """Raised when a provider returns malformed or unexpected responses."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="provider_response_error",
            status_code=502,
            details=details,
        )
