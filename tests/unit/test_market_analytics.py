"""Unit tests for deterministic market analytics and OllamaLLMClient."""

from datetime import UTC, datetime

import httpx
import pytest

from talent_scout.agent.llm.base import LLMConnectionError, LLMResponseError
from talent_scout.agent.llm.ollama import OllamaLLMClient
from talent_scout.agent.schemas import (
    JobSkillExtraction,
    RequestAnalysis,
    SkillSignal,
)
from talent_scout.analysis.market import compute_market_metrics
from talent_scout.analysis.skills import normalize_skill_name
from talent_scout.providers.jobs.schemas import JobPosting


def test_skill_normalization_variants() -> None:
    """Normalize common aliases to canonical skill names."""
    assert normalize_skill_name("postgres") == "PostgreSQL"
    assert normalize_skill_name("GenAI") == "Generative AI"
    assert normalize_skill_name("k8s") == "Kubernetes"
    assert normalize_skill_name("  Fast API ") == "FastAPI"
    assert normalize_skill_name("   ") == ""


def test_compute_market_metrics_no_double_counting_and_salary_separation() -> None:
    """Verify per-posting skill counting and strict salary currency/period/predicted separation."""
    now = datetime.now(UTC)
    postings = [
        JobPosting(
            id="mock:1",
            source="mock",
            source_job_id="1",
            title="Senior Python Developer",
            company="Acme",
            location="Bangalore",
            country="in",
            description="Python and Postgres",
            salary_min=2000000,
            salary_max=2400000,
            salary_currency="INR",
            salary_period="annual",
            salary_is_predicted=False,
            retrieved_at=now,
        ),
        JobPosting(
            id="mock:2",
            source="mock",
            source_job_id="2",
            title="GenAI Engineer",
            company="Beta",
            location="Bangalore",
            country="in",
            description="Python and LangGraph",
            salary_min=1800000,
            salary_max=2200000,
            salary_currency="INR",
            salary_period="annual",
            salary_is_predicted=True,
            retrieved_at=now,
        ),
        JobPosting(
            id="mock:3",
            source="mock",
            source_job_id="3",
            title="US Remote Python Engineer",
            company="Acme",
            location="Remote",
            country="us",
            description=None,
            salary_min=120000,
            salary_max=160000,
            salary_currency="USD",
            salary_period="annual",
            salary_is_predicted=False,
            retrieved_at=now,
        ),
    ]
    extractions = [
        JobSkillExtraction(
            job_id="mock:1",
            skills=[
                SkillSignal(
                    name="Python", category="programming_language", requirement_level="required"
                ),
                SkillSignal(
                    name="python3", category="programming_language", requirement_level="mentioned"
                ),
                SkillSignal(name="postgres", category="database", requirement_level="required"),
            ],
        ),
        JobSkillExtraction(
            job_id="mock:2",
            skills=[
                SkillSignal(
                    name="Python", category="programming_language", requirement_level="required"
                ),
                SkillSignal(name="LangGraph", category="genai_llm", requirement_level="required"),
            ],
        ),
    ]

    metrics = compute_market_metrics(postings, extractions, total_retrieved_postings=4)

    assert metrics.total_retrieved_postings == 4
    assert metrics.unique_postings == 3
    assert metrics.company_counts == {"Acme": 2, "Beta": 1}
    assert metrics.location_counts == {"Bangalore": 2, "Remote": 1}
    assert metrics.description_coverage_pct == 66.67
    assert metrics.missing_salary_rate_pct == 0.0

    # Three distinct salary groups: INR disclosed, INR predicted, USD disclosed
    assert len(metrics.salary_groups) == 3
    inr_disclosed = next(
        g for g in metrics.salary_groups if g.currency == "INR" and g.is_predicted is False
    )
    assert inr_disclosed.median_salary == 2200000.0
    assert inr_disclosed.supporting_job_ids == ["mock:1"]

    python_freq = next(f for f in metrics.skill_frequencies if f.skill == "Python")
    assert python_freq.job_count == 2  # Not 3 (no double-counting in mock:1)
    assert python_freq.mention_count == 3
    assert python_freq.prevalence_pct == 66.67
    assert python_freq.supporting_job_ids == ["mock:1", "mock:2"]


def test_compute_market_metrics_empty_postings() -> None:
    """Handle zero postings cleanly."""
    metrics = compute_market_metrics([], [], total_retrieved_postings=0)
    assert metrics.unique_postings == 0
    assert metrics.missing_salary_rate_pct == 100.0
    assert metrics.salary_groups == []


@pytest.mark.anyio
async def test_ollama_client_structured_output_and_errors() -> None:
    """Test OllamaLLMClient /api/chat JSON-schema parsing and error mapping."""

    def ok_handler(_request: httpx.Request) -> httpx.Response:
        content = RequestAnalysis(
            is_valid=True,
            target_roles=["Python Developer"],
            target_geography="Bangalore",
            country="in",
        ).model_dump_json()
        return httpx.Response(200, json={"message": {"content": content}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as client:
        llm = OllamaLLMClient(model="llama3.2", client=client)
        result = await llm.generate_structured(
            system_prompt="sys",
            user_prompt="usr",
            response_schema=RequestAnalysis,
        )
    assert result.is_valid is True
    assert result.target_roles == ["Python Developer"]

    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"message": {"content": "{not-valid-schema"}})

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_json_handler)) as client:
        llm = OllamaLLMClient(model="llama3.2", client=client)
        with pytest.raises(LLMResponseError):
            await llm.generate_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_schema=RequestAnalysis,
            )

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as client:
        llm = OllamaLLMClient(model="llama3.2", client=client)
        with pytest.raises(LLMConnectionError):
            await llm.generate_structured(
                system_prompt="sys",
                user_prompt="usr",
                response_schema=RequestAnalysis,
            )
