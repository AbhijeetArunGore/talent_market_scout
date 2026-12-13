"""Unit tests for Phase 6 MarketBrief schema, retries, abstention, and Markdown rendering."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from talent_scout.agent.llm.base import LLMConnectionError, LLMResponseError
from talent_scout.agent.llm.mock import MockLLMClient
from talent_scout.agent.schemas import JobSkillExtraction, SkillSignal
from talent_scout.analysis.pipeline import run_intelligence_pipeline
from talent_scout.providers.jobs.schemas import JobPosting, SearchProvenance
from talent_scout.reporting.generator import generate_reliable_market_brief
from talent_scout.reporting.renderer import (
    escape_markdown,
    export_market_brief_json,
    render_market_brief_markdown,
)
from talent_scout.reporting.schemas import (
    MARKET_BRIEF_SCHEMA_VERSION,
    BriefNarrativeDraft,
    MarketBrief,
    export_market_brief_json_schema,
)


def _sample_postings(count: int = 5, *, with_salary: bool = True) -> list[JobPosting]:
    now = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
    return [
        JobPosting(
            id=f"mock:{i}",
            source="mock",
            source_job_id=str(i),
            title="Applied AI Engineer" if i > 1 else "AI *Engineer* <script>alert(1)</script>",
            company="Acme [Corp]" if i == 1 else f"Company {i}",
            location="Bengaluru, Karnataka",
            country="in",
            description="Python FastAPI RAG LangGraph",
            salary_min=1500000 if with_salary else None,
            salary_max=2000000 if with_salary else None,
            salary_currency="INR" if with_salary else None,
            salary_period="annual" if with_salary else "unknown",
            salary_is_predicted=False if with_salary else None,
            source_url=f"https://www.adzuna.in/jobs/details/{i}",  # type: ignore[arg-type]
            created_at=now,
            retrieved_at=now,
        )
        for i in range(1, count + 1)
    ]


def _sample_extractions(postings: list[JobPosting]) -> list[JobSkillExtraction]:
    return [
        JobSkillExtraction(
            job_id=p.id,
            skills=[
                SkillSignal(
                    name="Python", category="programming_language", requirement_level="required"
                ),
                SkillSignal(name="FastAPI", category="framework", requirement_level="required"),
            ],
        )
        for p in postings
    ]


def _sample_provenance(count: int) -> list[SearchProvenance]:
    return [
        SearchProvenance(
            provider="mock",
            country="in",
            query={"job_title": "Applied AI Engineer"},
            pages_requested=1,
            pages_fetched=1,
            retrieved_at=datetime(2026, 12, 13, 12, 0, tzinfo=UTC),
            status="success" if count > 0 else "empty",
            retrieved_count=count,
            unique_count=count,
            valid_count=count,
        )
    ]


def test_market_brief_json_schema_and_strict_draft() -> None:
    """Verify JSON Schema export and extra='forbid' on BriefNarrativeDraft."""
    schema = export_market_brief_json_schema()
    assert schema["title"] == "MarketBrief"
    assert "metadata" in schema["properties"]

    with pytest.raises(ValidationError):
        BriefNarrativeDraft.model_validate(
            {
                "concise_findings": ["Finding 1"],
                "notable_skill_demand": "Python",
                "material_limitations": ["Small sample"],
                "confidence_summary": "Limited",
                "unexpected_extra": "disallowed",
            }
        )


@pytest.mark.anyio
async def test_reliable_brief_complete_and_round_trip() -> None:
    """Valid LLM narrative produces COMPLETE brief with round-trip JSON and deterministic MD."""
    postings = _sample_postings(5, with_salary=True)
    extractions = _sample_extractions(postings)
    intel = run_intelligence_pipeline(
        postings, extractions, reference_time=datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
    )
    llm = MockLLMClient()
    llm.register(
        BriefNarrativeDraft,
        BriefNarrativeDraft(
            concise_findings=["Python appears in 100% (5/5) of sampled postings."],
            major_market_observations=["All 5 postings are in Bangalore."],
            notable_skill_demand="Python and FastAPI lead demand.",
            material_limitations=["Small synthetic demonstration sample."],
            confidence_summary="Moderate evidence.",
            cited_job_ids=["mock:1", "mock:2"],
        ),
    )

    brief = await generate_reliable_market_brief(
        user_query="Analyze Applied AI Engineer roles",
        intelligence=intel,
        postings=postings,
        provenance_list=_sample_provenance(5),
        llm=llm,
    )

    assert brief.metadata.schema_version == MARKET_BRIEF_SCHEMA_VERSION
    assert brief.metadata.report_status == "COMPLETE"
    assert brief.executive_summary.is_fallback_narrative is False
    assert brief.generation_audit.attempt_count == 1
    assert brief.generation_audit.fallback_used is False

    # Round-trip JSON
    json_str = export_market_brief_json(brief)
    reloaded = MarketBrief.model_validate_json(json_str)
    assert reloaded.metadata.report_id == brief.metadata.report_id

    # Deterministic Markdown + escaping
    md_1 = render_market_brief_markdown(brief)
    md_2 = render_market_brief_markdown(brief)
    assert md_1 == md_2
    assert "## 13. Source Appendix" in md_1
    assert "\\<script\\>" in md_1
    assert "\\[Corp\\]" in md_1
    assert "[Source](https://www.adzuna.in/jobs/details/1)" in md_1


@pytest.mark.anyio
async def test_retry_succeeds_on_second_attempt() -> None:
    """First malformed LLM output triggers retry with feedback and succeeds on second attempt."""
    postings = _sample_postings(5)
    intel = run_intelligence_pipeline(postings, _sample_extractions(postings))

    calls = 0

    def flaky_handler(_sys: str, _usr: str) -> BriefNarrativeDraft:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise LLMResponseError("Truncated JSON")
        return BriefNarrativeDraft(
            concise_findings=["Recovered on second attempt."],
            notable_skill_demand="Python",
            material_limitations=["Sample size 5."],
            confidence_summary="Limited",
            cited_job_ids=["mock:1"],
        )

    llm = MockLLMClient()
    llm.register(BriefNarrativeDraft, flaky_handler)

    brief = await generate_reliable_market_brief(
        user_query="Analyze AI roles",
        intelligence=intel,
        postings=postings,
        provenance_list=_sample_provenance(5),
        llm=llm,
        max_llm_retries=2,
    )

    assert brief.generation_audit.attempt_count == 2
    assert brief.generation_audit.fallback_used is False
    assert brief.executive_summary.concise_findings == ["Recovered on second attempt."]


@pytest.mark.anyio
async def test_exhausted_retries_and_invalid_citations_fall_back() -> None:
    """Invalid cited_job_ids exhausts max_llm_retries and falls back deterministically."""
    postings = _sample_postings(5)
    intel = run_intelligence_pipeline(postings, _sample_extractions(postings))
    llm = MockLLMClient()
    llm.register(
        BriefNarrativeDraft,
        BriefNarrativeDraft(
            concise_findings=["Hallucinated citation"],
            notable_skill_demand="Python",
            material_limitations=["None"],
            confidence_summary="High",
            cited_job_ids=["mock:nonexistent-999"],
        ),
    )

    brief = await generate_reliable_market_brief(
        user_query="Analyze AI roles",
        intelligence=intel,
        postings=postings,
        provenance_list=_sample_provenance(5),
        llm=llm,
        max_llm_retries=2,
    )

    assert brief.generation_audit.attempt_count == 3
    assert brief.generation_audit.fallback_used is True
    assert brief.generation_audit.failure_category == "factual_consistency_failed"
    assert brief.executive_summary.is_fallback_narrative is True


@pytest.mark.anyio
async def test_connection_error_does_not_retry_and_falls_back() -> None:
    """LLMConnectionError is not retried in validation loop and falls back immediately."""
    postings = _sample_postings(5)
    intel = run_intelligence_pipeline(postings, _sample_extractions(postings))
    llm = MockLLMClient()
    llm.register(BriefNarrativeDraft, LLMConnectionError("Ollama unreachable"))

    brief = await generate_reliable_market_brief(
        user_query="Analyze AI roles",
        intelligence=intel,
        postings=postings,
        provenance_list=_sample_provenance(5),
        llm=llm,
        max_llm_retries=2,
    )

    assert brief.generation_audit.attempt_count == 1
    assert brief.generation_audit.fallback_used is True
    assert brief.generation_audit.failure_category == "llm_unavailable"
    assert brief.executive_summary.is_fallback_narrative is True


@pytest.mark.anyio
async def test_abstention_zero_postings_and_partial_status() -> None:
    """Zero postings abstain with INSUFFICIENT_EVIDENCE; missing salary yields PARTIAL."""
    empty_intel = run_intelligence_pipeline([], [])
    llm = MockLLMClient()  # Must not be called

    abstained = await generate_reliable_market_brief(
        user_query="Analyze AI roles",
        intelligence=empty_intel,
        postings=[],
        provenance_list=_sample_provenance(0),
        llm=llm,
    )
    assert abstained.metadata.report_status == "INSUFFICIENT_EVIDENCE"
    assert abstained.generation_audit.attempt_count == 0
    assert len(llm.calls) == 0

    no_salary_postings = _sample_postings(5, with_salary=False)
    partial_intel = run_intelligence_pipeline(
        no_salary_postings, _sample_extractions(no_salary_postings)
    )
    partial_brief = await generate_reliable_market_brief(
        user_query="Analyze AI roles",
        intelligence=partial_intel,
        postings=no_salary_postings,
        provenance_list=_sample_provenance(5),
        llm=None,
    )
    assert partial_brief.metadata.report_status == "PARTIAL"
    assert "No postings contained valid numeric salary" in render_market_brief_markdown(
        partial_brief
    )


def test_escape_markdown_sanitizes_control_chars() -> None:
    """escape_markdown neutralizes script tags, links, and formatting."""
    assert escape_markdown("<b>Lead</b> [AI] *Dev*") == "\\<b\\>Lead\\</b\\> \\[AI\\] \\*Dev\\*"
