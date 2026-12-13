"""End-to-end integration tests for Phase 6 MarketBrief in HITL LangGraph workflow."""

from pathlib import Path

import pytest
from tests.fixtures.adzuna_fixtures import (
    SYNTHETIC_ADZUNA_PAGE_1,
    SYNTHETIC_ADZUNA_PAGE_2,
)
from tests.integration.test_agent_graph import _build_happy_llm

from talent_scout.agent.llm.base import LLMConnectionError
from talent_scout.agent.schemas import MarketReportNarrative
from talent_scout.config.settings import Settings
from talent_scout.providers.jobs.mock import MockJobProvider
from talent_scout.reporting.schemas import BriefNarrativeDraft
from talent_scout.services.research import (
    get_market_research_result,
    resume_market_research,
    start_market_research,
)


@pytest.mark.anyio
async def test_phase6_hitl_produces_market_brief_and_exports(tmp_path: Path) -> None:
    """Full HITL flow produces MarketBrief, Markdown, and JSON exports."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="sqlite",
        checkpoint_sqlite_path=str(tmp_path / "phase6.sqlite"),
    )
    provider = MockJobProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm = _build_happy_llm()
    llm.register(
        BriefNarrativeDraft,
        BriefNarrativeDraft(
            concise_findings=["3 unique postings analysed in Bangalore/Hyderabad sample."],
            notable_skill_demand="Python and FastAPI lead the sampled postings.",
            material_limitations=["Synthetic demonstration fixtures only."],
            confidence_summary="Limited evidence due to sample size (n=3).",
            cited_job_ids=["mock:adz-1001"],
        ),
    )

    started = await start_market_research(
        "Analyze Python and GenAI engineers in Bangalore",
        provider=provider,
        llm=llm,
        settings=settings,
        thread_id="phase6-thread-1",
    )
    assert started.execution_status == "awaiting_approval"

    resumed = await resume_market_research(
        "phase6-thread-1",
        {"decision": "approve"},
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert resumed.execution_status == "completed"
    assert resumed.market_brief is not None
    assert resumed.market_brief.metadata.report_status == "PARTIAL"
    assert resumed.market_brief.executive_summary.is_fallback_narrative is False

    fetched = await get_market_research_result(
        "phase6-thread-1",
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert fetched.available is True
    assert fetched.market_brief is not None
    assert fetched.markdown is not None
    assert "# Talent Market Brief" in fetched.markdown
    assert fetched.json_export is not None


@pytest.mark.anyio
async def test_phase6_llm_failure_uses_deterministic_fallback_in_graph(
    tmp_path: Path,
) -> None:
    """If narrative LLM fails during report generation, graph still completes with fallback."""
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="sqlite",
        checkpoint_sqlite_path=str(tmp_path / "phase6_fallback.sqlite"),
    )
    provider = MockJobProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm = _build_happy_llm()
    llm.register(BriefNarrativeDraft, LLMConnectionError("Ollama dropped"))
    llm.register(MarketReportNarrative, LLMConnectionError("Ollama dropped"))

    await start_market_research(
        "Analyze Python engineers in Bangalore",
        provider=provider,
        llm=llm,
        settings=settings,
        thread_id="phase6-fallback-1",
    )
    resumed = await resume_market_research(
        "phase6-fallback-1",
        {"decision": "approve"},
        provider=provider,
        llm=llm,
        settings=settings,
    )

    assert resumed.execution_status == "completed"
    assert resumed.market_brief is not None
    assert resumed.market_brief.generation_audit.fallback_used is True
    assert resumed.market_brief.executive_summary.is_fallback_narrative is True
