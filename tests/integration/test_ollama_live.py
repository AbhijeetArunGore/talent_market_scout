"""Opt-in live Ollama integration test (skipped by default)."""

import os

import pytest

from talent_scout.agent.llm.ollama import OllamaLLMClient
from talent_scout.agent.schemas import RequestAnalysis
from talent_scout.config.settings import Settings

_RUN_LIVE = os.getenv("RUN_LIVE_OLLAMA_TESTS") == "1"


@pytest.mark.skipif(
    not _RUN_LIVE,
    reason="Set RUN_LIVE_OLLAMA_TESTS=1 with a running Ollama server to execute live LLM tests.",
)
@pytest.mark.anyio
async def test_live_ollama_structured_request_analysis() -> None:
    """Verify configured local Ollama model returns valid RequestAnalysis JSON."""
    settings = Settings()
    llm = OllamaLLMClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout=settings.ollama_timeout,
    )
    try:
        result = await llm.generate_structured(
            system_prompt="Parse the hiring request into RequestAnalysis JSON.",
            user_prompt="Find Senior Python Developers in Bangalore.",
            response_schema=RequestAnalysis,
        )
        assert result.is_valid is True
    finally:
        await llm.aclose()
