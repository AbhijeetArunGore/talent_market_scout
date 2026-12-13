"""Integration tests for Phase 5 intelligence pipeline and LangGraph integration."""

from datetime import UTC, datetime

import pytest
from tests.fixtures.adzuna_fixtures import (
    SYNTHETIC_ADZUNA_PAGE_1,
    SYNTHETIC_ADZUNA_PAGE_2,
)
from tests.integration.test_agent_graph import _build_happy_llm

from talent_scout.agent.graph import run_market_research
from talent_scout.analysis.pipeline import run_intelligence_pipeline
from talent_scout.config.settings import Settings
from talent_scout.providers.jobs.mock import MockJobProvider


def test_intelligence_pipeline_handles_empty_dataset() -> None:
    """Pipeline returns clean zero-count reports on empty datasets."""
    report = run_intelligence_pipeline(
        [],
        [],
        reference_time=datetime(2026, 12, 13, 12, 0, tzinfo=UTC),
    )
    assert report.data_quality.unique_records == 0
    assert report.confidence.overall_label == "Insufficient evidence"
    assert report.insights == []
    assert "Not retrieved" in report.historical_data_status


@pytest.mark.anyio
async def test_langgraph_includes_phase5_intelligence_report(
    test_settings: Settings,
) -> None:
    """LangGraph analyze_market_node populates intelligence_report and report.metadata."""
    provider = MockJobProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm = _build_happy_llm()

    final_state = await run_market_research(
        "Analyze Python and GenAI engineers in Bangalore",
        provider=provider,
        llm=llm,
        settings=test_settings,
        request_id="phase5-int-001",
    )

    assert final_state["execution_status"] == "completed"
    intel = final_state.get("intelligence_report")
    assert intel is not None
    assert intel.data_quality.unique_records == 3
    assert intel.geography.city_counts.get("Bangalore") == 2
    assert len(intel.insights) >= 3

    report = final_state["report"]
    assert report is not None
    assert report.metadata.get("intelligence") is not None
