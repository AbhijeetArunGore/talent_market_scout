"""Deterministic mock LLM client for offline unit and graph testing."""

from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel

from talent_scout.agent.llm.base import BaseLLMClient

TModel = TypeVar("TModel", bound=BaseModel)
ResponseProvider = BaseModel | Callable[[str, str], BaseModel] | Exception


class MockLLMClient(BaseLLMClient):
    """Deterministic mock LLM returning preconfigured schema instances or errors."""

    provider_name = "mock"
    model_name = "mock-llm"

    def __init__(
        self,
        responses: dict[type[BaseModel], ResponseProvider] | None = None,
    ) -> None:
        self._responses: dict[type[BaseModel], ResponseProvider] = dict(responses or {})
        self.calls: list[tuple[str, str, str]] = []

    def register(
        self, schema: type[TModel], response: TModel | Callable[[str, str], TModel] | Exception
    ) -> None:
        """Register a deterministic response, callable, or exception for a schema."""
        self._responses[schema] = response

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[TModel],
    ) -> TModel:
        """Return the registered response for response_schema or raise if configured."""
        self.calls.append((response_schema.__name__, system_prompt, user_prompt))
        entry: Any = self._responses.get(response_schema)
        if entry is None:
            raise ValueError(
                f"MockLLMClient has no registered response for {response_schema.__name__}."
            )
        if isinstance(entry, Exception):
            raise entry
        result = entry(system_prompt, user_prompt) if callable(entry) else entry
        return response_schema.model_validate(result)
