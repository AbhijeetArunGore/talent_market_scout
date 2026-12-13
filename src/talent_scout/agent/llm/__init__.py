"""LLM client abstractions and implementations."""

from talent_scout.agent.llm.base import (
    BaseLLMClient,
    LLMConnectionError,
    LLMError,
    LLMResponseError,
)
from talent_scout.agent.llm.factory import create_llm_client
from talent_scout.agent.llm.mock import MockLLMClient
from talent_scout.agent.llm.ollama import OllamaLLMClient

__all__ = [
    "BaseLLMClient",
    "LLMConnectionError",
    "LLMError",
    "LLMResponseError",
    "MockLLMClient",
    "OllamaLLMClient",
    "create_llm_client",
]
