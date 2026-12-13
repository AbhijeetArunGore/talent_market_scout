"""End-to-end LangGraph workflow tests using MockJobProvider and MockLLMClient."""

from datetime import datetime
from typing import Any

import pytest
from tests.fixtures.adzuna_fixtures import (
    SYNTHETIC_ADZUNA_PAGE_1,
    SYNTHETIC_ADZUNA_PAGE_2,
)

from talent_scout.agent.graph import run_market_research
from talent_scout.agent.llm.base import LLMConnectionError, LLMResponseError
from talent_scout.agent.llm.mock import MockLLMClient
from talent_scout.agent.schemas import (
    BatchSkillExtraction,
    JobSkillExtraction,
    MarketReportNarrative,
    PlannedSearchQuery,
    ReportFinding,
    RequestAnalysis,
    ResearchPlan,
    SkillSignal,
)
from talent_scout.config.settings import Settings
from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.providers.jobs.exceptions import ProviderTimeoutError
from talent_scout.providers.jobs.mock import MockJobProvider
from talent_scout.providers.jobs.schemas import (
    JobPosting,
    JobSearchQuery,
    JobSearchResult,
    RawJobPage,
)


def _build_happy_llm(cited_job_id: str = "mock:adz-1001") -> MockLLMClient:
    llm = MockLLMClient()
    llm.register(
        RequestAnalysis,
        RequestAnalysis(
            is_valid=True,
            target_roles=["Python Developer", "Generative AI Engineer"],
            skills_or_technologies=["Python", "FastAPI", "PostgreSQL"],
            target_geography="Bangalore",
            country="in",
            requested_dimensions=["skills", "salary", "employers"],
        ),
    )
    llm.register(
        ResearchPlan,
        ResearchPlan(
            original_request="Analyze Python & GenAI engineers in Bangalore",
            target_roles=["Python Developer"],
            target_geography="Bangalore",
            country="in",
            requested_dimensions=["skills", "salary"],
            search_queries=[
                PlannedSearchQuery(
                    job_title="Python Developer",
                    location="Bangalore",
                    country="in",
                    keywords=["FastAPI"],
                    rationale="Primary Python backend & GenAI market query.",
                )
            ],
        ),
    )
    llm.register(
        BatchSkillExtraction,
        BatchSkillExtraction(
            items=[
                JobSkillExtraction(
                    job_id="mock:adz-1001",
                    skills=[
                        SkillSignal(
                            name="Python",
                            category="programming_language",
                            requirement_level="required",
                        ),
                        SkillSignal(
                            name="FastAPI",
                            category="framework",
                            requirement_level="required",
                        ),
                        SkillSignal(
                            name="postgres",
                            category="database",
                            requirement_level="required",
                        ),
                    ],
                ),
                JobSkillExtraction(
                    job_id="mock:adz-1002",
                    skills=[
                        SkillSignal(
                            name="Python",
                            category="programming_language",
                            requirement_level="required",
                        ),
                        SkillSignal(
                            name="Docker",
                            category="devops_infra",
                            requirement_level="mentioned",
                        ),
                    ],
                ),
            ]
        ),
    )
    llm.register(
        MarketReportNarrative,
        MarketReportNarrative(
            executive_summary="Retrieved 3 unique postings in Bangalore/Hyderabad sample.",
            research_scope_and_methodology="Evaluated Adzuna-shaped mock postings.",
            job_market_snapshot="3 unique postings analyzed.",
            most_requested_skills_summary="Python and FastAPI appear in sampled postings.",
            skill_combinations_summary="Python + FastAPI co-occur in adz-1001.",
            experience_and_hiring_requirements="Limited explicit experience metadata.",
            salary_insights="One disclosed INR posting and one predicted INR posting.",
            location_and_employer_insights="Bangalore and Hyderabad represented.",
            emerging_or_notable_signals=[
                ReportFinding(
                    statement="FastAPI and PostgreSQL requested together.",
                    is_interpretation=False,
                    supporting_job_ids=[cited_job_id],
                )
            ],
            recommendations=[
                ReportFinding(
                    statement="Highlight FastAPI and PostgreSQL in job descriptions.",
                    is_interpretation=True,
                    supporting_job_ids=[cited_job_id],
                )
            ],
            data_limitations=["Sample uses synthetic mock fixtures; descriptions are snippets."],
        ),
    )
    return llm


@pytest.mark.anyio
async def test_graph_complete_workflow_success(test_settings: Settings) -> None:
    """Execute the full LangGraph workflow end-to-end with MockJobProvider and MockLLMClient."""
    provider = MockJobProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm = _build_happy_llm()

    final_state = await run_market_research(
        "Analyze Python and GenAI engineers in Bangalore",
        provider=provider,
        llm=llm,
        settings=test_settings,
        request_id="req-001",
    )

    assert final_state["execution_status"] == "completed"
    report = final_state["report"]
    assert report is not None
    assert report.request_id == "req-001"
    assert report.metrics.unique_postings == 3
    assert len(report.evidence_references) == 3
    assert report.metrics.skill_frequencies[0].skill == "Python"


@pytest.mark.anyio
async def test_graph_rejects_invalid_or_empty_request(test_settings: Settings) -> None:
    """Empty or invalid requests route directly to END with request_rejected."""
    provider = MockJobProvider()
    llm = MockLLMClient()

    final_state = await run_market_research(
        " ",
        provider=provider,
        llm=llm,
        settings=test_settings,
    )
    assert final_state["execution_status"] == "request_rejected"
    assert final_state.get("report") is None


@pytest.mark.anyio
async def test_graph_handles_zero_jobs_found(test_settings: Settings) -> None:
    """Zero retrieved postings route cleanly to END with no_jobs_found."""
    provider = MockJobProvider(records=[])
    llm = _build_happy_llm()

    final_state = await run_market_research(
        "Analyze Python engineers in Bangalore",
        provider=provider,
        llm=llm,
        settings=test_settings,
    )

    assert final_state["execution_status"] == "no_jobs_found"
    assert final_state["retrieved_jobs"] == []
    assert final_state.get("report") is None


@pytest.mark.anyio
async def test_graph_partial_provider_failure_still_completes(test_settings: Settings) -> None:
    """If one search query fails and another succeeds, workflow completes with warning."""

    class PartialFailProvider(BaseJobProvider):
        provider_name = "partial_mock"

        async def fetch_page(self, query: JobSearchQuery, page: int) -> RawJobPage:
            raise NotImplementedError

        def normalize_record(
            self, raw_record: dict[str, Any], *, country: str, retrieved_at: datetime
        ) -> JobPosting:
            raise NotImplementedError

        async def search_jobs(
            self, query: JobSearchQuery, *, max_pages: int | None = None
        ) -> JobSearchResult:
            if "Fail" in query.job_title:
                raise ProviderTimeoutError("Query timed out")
            return await MockJobProvider(records=[SYNTHETIC_ADZUNA_PAGE_1[0]]).search_jobs(
                query, max_pages=max_pages
            )

    llm = _build_happy_llm()
    llm.register(
        ResearchPlan,
        ResearchPlan(
            original_request="Analyze Python engineers",
            target_roles=["Python Developer", "Fail Role"],
            country="in",
            search_queries=[
                PlannedSearchQuery(job_title="Fail Role", country="in", rationale="First"),
                PlannedSearchQuery(job_title="Python Developer", country="in", rationale="Second"),
            ],
        ),
    )

    final_state = await run_market_research(
        "Analyze Python engineers",
        provider=PartialFailProvider(),
        llm=llm,
        settings=test_settings,
    )

    assert final_state["execution_status"] == "completed"
    assert any("Fail Role" in w for w in final_state.get("warnings", []))


@pytest.mark.anyio
async def test_graph_complete_provider_failure(test_settings: Settings) -> None:
    """If all provider queries fail, route to END with retrieval_failed."""

    class AllFailProvider(BaseJobProvider):
        provider_name = "fail_mock"

        async def fetch_page(self, query: JobSearchQuery, page: int) -> RawJobPage:
            raise NotImplementedError

        def normalize_record(
            self, raw_record: dict[str, Any], *, country: str, retrieved_at: datetime
        ) -> JobPosting:
            raise NotImplementedError

        async def search_jobs(
            self, query: JobSearchQuery, *, max_pages: int | None = None
        ) -> JobSearchResult:
            raise ProviderTimeoutError("Provider unreachable")

    llm = _build_happy_llm()
    final_state = await run_market_research(
        "Analyze Python engineers",
        provider=AllFailProvider(),
        llm=llm,
        settings=test_settings,
    )
    assert final_state["execution_status"] == "retrieval_failed"


@pytest.mark.anyio
async def test_graph_llm_unavailable_and_invalid_output(test_settings: Settings) -> None:
    """LLMConnectionError and LLMResponseError terminate cleanly with failed status."""
    provider = MockJobProvider(records=SYNTHETIC_ADZUNA_PAGE_1)

    llm_down = MockLLMClient()
    llm_down.register(RequestAnalysis, LLMConnectionError("Ollama offline"))
    state_down = await run_market_research(
        "Analyze Python engineers", provider=provider, llm=llm_down, settings=test_settings
    )
    assert state_down["execution_status"] == "failed"

    llm_bad = _build_happy_llm()
    llm_bad.register(BatchSkillExtraction, LLMResponseError("Invalid JSON"))
    state_bad = await run_market_research(
        "Analyze Python engineers", provider=provider, llm=llm_bad, settings=test_settings
    )
    assert state_bad["execution_status"] == "failed"


@pytest.mark.anyio
async def test_graph_missing_salary_data_adds_warning(test_settings: Settings) -> None:
    """When retrieved jobs have no salary fields, analytics sets sample_size=0 and warns."""
    no_salary_record = {
        "id": "adz-999",
        "title": "Python Developer",
        "description": "Python and SQL",
        "company": {"display_name": "NoPay Info"},
        "location": {"display_name": "Bangalore"},
    }
    provider = MockJobProvider(records=[no_salary_record])
    llm = _build_happy_llm(cited_job_id="mock:adz-999")

    final_state = await run_market_research(
        "Analyze Python engineers", provider=provider, llm=llm, settings=test_settings
    )

    assert final_state["execution_status"] == "completed"
    report = final_state["report"]
    assert report is not None
    assert report.metrics.salary_sample_size == 0
    assert report.metrics.missing_salary_rate_pct == 100.0
    assert any("No valid salary observations" in w for w in report.warnings)


@pytest.mark.anyio
async def test_graph_report_validation_catches_fabricated_job_id(
    test_settings: Settings,
) -> None:
    """validate_report_node rejects reports citing non-existent job IDs."""
    provider = MockJobProvider(records=[SYNTHETIC_ADZUNA_PAGE_1[0]])
    llm = _build_happy_llm(cited_job_id="mock:fabricated-9999")

    final_state = await run_market_research(
        "Analyze Python engineers", provider=provider, llm=llm, settings=test_settings
    )

    assert final_state["execution_status"] == "failed"
    assert any("unknown job_id" in err for err in final_state.get("errors", []))
