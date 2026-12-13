"""Ollama LLM client using Ollama's JSON-schema structured output API."""

import json
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from talent_scout.agent.llm.base import (
    BaseLLMClient,
    LLMConnectionError,
    LLMResponseError,
)
from talent_scout.observability.logging import get_logger

TModel = TypeVar("TModel", bound=BaseModel)
logger = get_logger(__name__)


class OllamaLLMClient(BaseLLMClient):
    """Async Ollama client calling /api/chat with JSON-schema constraints."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.2",
        timeout: float = 60.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self.model_name = model
        self._timeout = timeout
        self._external_client = client
        self._owned_client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._external_client is not None:
            return self._external_client
        if self._owned_client is None:
            self._owned_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout),
                headers={"Accept": "application/json"},
            )
        return self._owned_client

    async def aclose(self) -> None:
        """Close owned HTTPX client resources."""
        if self._owned_client is not None:
            await self._owned_client.aclose()
            self._owned_client = None

    async def list_models(self) -> list[str]:
        """Return installed Ollama model names via GET /api/tags."""
        client = await self._get_client()
        try:
            response = await client.get(f"{self._base_url}/api/tags")
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as exc:
            raise LLMConnectionError(
                f"Ollama timed out after {self._timeout}s.",
                details={"base_url": self._base_url},
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMConnectionError(
                f"Failed to connect to Ollama at {self._base_url}.",
                details={"error_type": type(exc).__name__},
            ) from exc
        except ValueError as exc:
            raise LLMResponseError("Ollama /api/tags returned invalid JSON.") from exc

        models = payload.get("models", []) if isinstance(payload, dict) else []
        return [str(item["name"]) for item in models if isinstance(item, dict) and item.get("name")]

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[TModel],
    ) -> TModel:
        """Invoke Ollama /api/chat with format=<json_schema> and validate with Pydantic."""
        client = await self._get_client()
        request_body = {
            "model": self.model_name,
            "stream": False,
            "options": {"temperature": 0},
            "format": response_schema.model_json_schema(),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        try:
            response = await client.post(f"{self._base_url}/api/chat", json=request_body)
        except httpx.TimeoutException as exc:
            raise LLMConnectionError(
                f"Ollama generation timed out after {self._timeout}s.",
                details={"model": self.model_name},
            ) from exc
        except httpx.RequestError as exc:
            raise LLMConnectionError(
                f"Unable to reach Ollama at {self._base_url}.",
                details={"model": self.model_name, "error_type": type(exc).__name__},
            ) from exc

        if response.status_code >= 400:
            raise LLMResponseError(
                f"Ollama returned HTTP {response.status_code}.",
                details={"status_code": response.status_code, "model": self.model_name},
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise LLMResponseError("Ollama returned non-JSON HTTP response.") from exc

        message = payload.get("message") if isinstance(payload, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LLMResponseError(
                "Ollama response did not include message.content.",
                details={"model": self.model_name},
            )

        try:
            return response_schema.model_validate_json(content)
        except ValidationError:
            logger.warning(
                "ollama_schema_validation_failed",
                model=self.model_name,
                schema=response_schema.__name__,
            )
            try:
                parsed = json.loads(content)
                return response_schema.model_validate(parsed)
            except (ValueError, ValidationError) as inner_exc:
                raise LLMResponseError(
                    f"Ollama output failed {response_schema.__name__} validation.",
                    details={"schema": response_schema.__name__},
                ) from inner_exc
