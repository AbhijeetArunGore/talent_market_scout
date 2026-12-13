"""LLM client interface and structured output exceptions."""

from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel

from talent_scout.exceptions import ExternalServiceError

TModel = TypeVar("TModel", bound=BaseModel)


class LLMError(ExternalServiceError):
    """Base exception for LLM runtime failures."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "llm_error",
        status_code: int = 502,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, details=details)
        self.code = code
        self.status_code = status_code


class LLMConnectionError(LLMError):
    """Raised when the configured LLM runtime is unreachable or times out."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="llm_connection_error",
            status_code=503,
            details=details,
        )


class LLMResponseError(LLMError):
    """Raised when the LLM returns malformed or schema-invalid output."""

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            message,
            code="llm_response_error",
            status_code=502,
            details=details,
        )


class BaseLLMClient(ABC):
    """Abstract interface for structured LLM generation."""

    provider_name: str
    model_name: str

    @abstractmethod
    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[TModel],
    ) -> TModel:
        """Generate a response validated against the given Pydantic schema."""
