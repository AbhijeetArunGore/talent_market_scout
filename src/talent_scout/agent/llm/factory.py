"""LLM client factory."""

from talent_scout.agent.llm.base import BaseLLMClient
from talent_scout.agent.llm.mock import MockLLMClient
from talent_scout.agent.llm.ollama import OllamaLLMClient
from talent_scout.config.settings import Settings


def create_llm_client(
    settings: Settings,
    *,
    use_mock: bool = False,
) -> BaseLLMClient:
    """Create the configured LLM client instance."""
    if use_mock:
        return MockLLMClient()
    return OllamaLLMClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout=settings.ollama_timeout,
    )
