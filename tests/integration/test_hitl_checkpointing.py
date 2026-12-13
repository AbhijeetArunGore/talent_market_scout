"""Integration tests for Phase 4 HITL approval gate and SQLite checkpointing."""

from pathlib import Path
from typing import Any

import pytest
from tests.fixtures.adzuna_fixtures import (
    SYNTHETIC_ADZUNA_PAGE_1,
    SYNTHETIC_ADZUNA_PAGE_2,
)
from tests.integration.test_agent_graph import _build_happy_llm

from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError, ValidationError
from talent_scout.providers.jobs.exceptions import ProviderTimeoutError
from talent_scout.providers.jobs.mock import MockJobProvider
from talent_scout.providers.jobs.schemas import JobSearchQuery, JobSearchResult
from talent_scout.services.research import (
    get_market_research_result,
    get_market_research_status,
    resume_market_research,
    start_market_research,
)


class SpyMockProvider(MockJobProvider):
    """MockJobProvider that records every search_jobs invocation."""

    def __init__(self, records: list[dict[str, Any]] | None = None) -> None:
        super().__init__(records=records)
        self.search_calls: list[JobSearchQuery] = []

    async def search_jobs(
        self, query: JobSearchQuery, *, max_pages: int | None = None
    ) -> JobSearchResult:
        self.search_calls.append(query)
        return await super().search_jobs(query, max_pages=max_pages)


def _sqlite_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="sqlite",
        checkpoint_sqlite_path=str(tmp_path / "checkpoints" / "test_hitl.sqlite"),
        checkpoint_busy_timeout=5.0,
        agent_max_search_queries=3,
        agent_max_jobs=100,
    )


@pytest.mark.anyio
async def test_hitl_pauses_before_retrieval_and_approves(tmp_path: Path) -> None:
    """Start pauses at interrupt(), makes 0 provider calls, and approve completes same thread."""
    settings = _sqlite_settings(tmp_path)
    provider = SpyMockProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm = _build_happy_llm()

    started = await start_market_research(
        "Analyze Python and GenAI engineers in Bangalore",
        provider=provider,
        llm=llm,
        settings=settings,
    )

    assert started.execution_status == "awaiting_approval"
    assert started.approval_request is not None
    assert started.approval_request.thread_id == started.thread_id
    assert started.approval_request.proposed_target_roles == ["Python Developer"]
    assert started.report is None
    assert len(provider.search_calls) == 0

    resumed = await resume_market_research(
        started.thread_id,
        {"decision": "approve", "reason": "Looks good"},
        provider=provider,
        llm=llm,
        settings=settings,
    )

    assert resumed.thread_id == started.thread_id
    assert resumed.execution_status == "completed"
    assert resumed.approval_status == "approved"
    assert resumed.report is not None
    assert resumed.report.metrics.unique_postings == 3
    assert len(provider.search_calls) == 1


@pytest.mark.anyio
async def test_hitl_edit_and_approve_uses_modified_plan(tmp_path: Path) -> None:
    """edit_and_approve validates edits and executes the modified search queries & max_jobs."""
    settings = _sqlite_settings(tmp_path)
    provider = SpyMockProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm = _build_happy_llm()

    started = await start_market_research(
        "Analyze Python engineers in Bangalore",
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert started.execution_status == "awaiting_approval"

    resumed = await resume_market_research(
        started.thread_id,
        {
            "decision": "edit_and_approve",
            "reason": "Narrow to Hyderabad and limit to 2 jobs",
            "edits": {
                "target_roles": ["Staff Python Platform Engineer"],
                "target_geography": "Hyderabad",
                "search_queries": [
                    {
                        "job_title": "Staff Python Platform Engineer",
                        "location": "Hyderabad",
                        "country": "in",
                        "keywords": ["Python"],
                        "rationale": "Human-edited scope",
                    }
                ],
                "max_jobs": 2,
            },
        },
        provider=provider,
        llm=llm,
        settings=settings,
    )

    assert resumed.execution_status == "completed"
    assert len(provider.search_calls) == 1
    assert provider.search_calls[0].job_title == "Staff Python Platform Engineer"
    assert provider.search_calls[0].location == "Hyderabad"
    assert resumed.report is not None
    assert resumed.report.metrics.unique_postings == 2


@pytest.mark.anyio
async def test_hitl_reject_terminates_without_retrieval(tmp_path: Path) -> None:
    """Rejecting the plan terminates cleanly without calling the job provider."""
    settings = _sqlite_settings(tmp_path)
    provider = SpyMockProvider(records=SYNTHETIC_ADZUNA_PAGE_1)
    llm = _build_happy_llm()

    started = await start_market_research(
        "Analyze Python engineers in Bangalore",
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert started.execution_status == "awaiting_approval"

    rejected = await resume_market_research(
        started.thread_id,
        {"decision": "reject", "reason": "Scope is out of budget"},
        provider=provider,
        llm=llm,
        settings=settings,
    )

    assert rejected.execution_status == "rejected"
    assert rejected.approval_status == "rejected"
    assert rejected.report is None
    assert len(provider.search_calls) == 0


@pytest.mark.anyio
async def test_hitl_invalid_decision_and_excessive_edits_do_not_approve(
    tmp_path: Path,
) -> None:
    """Missing/invalid decisions and over-limit edits stay awaiting_approval with 0 retrieval."""
    settings = _sqlite_settings(tmp_path)
    provider = SpyMockProvider(records=SYNTHETIC_ADZUNA_PAGE_1)
    llm = _build_happy_llm()

    started = await start_market_research(
        "Analyze Python engineers",
        provider=provider,
        llm=llm,
        settings=settings,
    )

    # 1. Missing/invalid decision
    invalid_res = await resume_market_research(
        started.thread_id,
        {"decision": "auto_yes"},
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert invalid_res.execution_status == "awaiting_approval"
    assert len(provider.search_calls) == 0

    # 2. Excessive max_jobs edit (>100)
    over_limit_res = await resume_market_research(
        started.thread_id,
        {
            "decision": "edit_and_approve",
            "edits": {"max_jobs": 250},
        },
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert over_limit_res.execution_status == "awaiting_approval"
    assert len(provider.search_calls) == 0

    # 3. Valid approval still succeeds on the same thread
    approved_res = await resume_market_research(
        started.thread_id,
        {"decision": "approve"},
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert approved_res.execution_status == "completed"
    assert len(provider.search_calls) == 1


@pytest.mark.anyio
async def test_hitl_restart_and_resume_across_fresh_instances(tmp_path: Path) -> None:
    """Simulate process restart: new settings/provider/llm resume from SQLite checkpoint."""
    db_file = tmp_path / "restart.sqlite"
    settings_1 = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="sqlite",
        checkpoint_sqlite_path=str(db_file),
    )

    started = await start_market_research(
        "Analyze Python engineers in Bangalore",
        provider=SpyMockProvider(records=SYNTHETIC_ADZUNA_PAGE_1),
        llm=_build_happy_llm(),
        settings=settings_1,
        thread_id="thread-restart-001",
    )
    assert started.execution_status == "awaiting_approval"
    assert db_file.exists()

    # Fresh instances simulating application restart
    settings_2 = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="sqlite",
        checkpoint_sqlite_path=str(db_file),
    )
    provider_2 = SpyMockProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm_2 = _build_happy_llm()

    status_before = await get_market_research_status(
        "thread-restart-001",
        provider=provider_2,
        llm=llm_2,
        settings=settings_2,
    )
    assert status_before.found is True
    assert status_before.execution_status == "awaiting_approval"
    assert status_before.has_report is False

    # Repeated status lookup does not trigger retrieval
    status_repeat = await get_market_research_status(
        "thread-restart-001",
        provider=provider_2,
        llm=llm_2,
        settings=settings_2,
    )
    assert status_repeat.execution_status == "awaiting_approval"
    assert len(provider_2.search_calls) == 0

    # Resume after restart
    resumed = await resume_market_research(
        "thread-restart-001",
        {"decision": "approve"},
        provider=provider_2,
        llm=llm_2,
        settings=settings_2,
    )
    assert resumed.execution_status == "completed"
    assert resumed.report is not None

    # Result remains retrievable after completion
    fetched = await get_market_research_result(
        "thread-restart-001",
        provider=provider_2,
        llm=llm_2,
        settings=settings_2,
    )
    assert fetched.available is True
    assert fetched.report is not None
    assert fetched.report.metrics.unique_postings == 3

    # Duplicate resume after completion does NOT re-run provider
    dup_resume = await resume_market_research(
        "thread-restart-001",
        {"decision": "approve"},
        provider=provider_2,
        llm=llm_2,
        settings=settings_2,
    )
    assert dup_resume.execution_status == "completed"
    assert len(provider_2.search_calls) == 1
    assert any("duplicate resume" in w.lower() for w in dup_resume.warnings)


@pytest.mark.anyio
async def test_hitl_unknown_and_invalid_thread_ids(tmp_path: Path) -> None:
    """Unknown thread_id returns not_found on status/result and ValidationError on resume."""
    settings = _sqlite_settings(tmp_path)
    provider = SpyMockProvider()
    llm = _build_happy_llm()

    status = await get_market_research_status(
        "nonexistent-thread-1",
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert status.found is False
    assert status.execution_status == "not_found"

    result = await get_market_research_result(
        "nonexistent-thread-1",
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert result.available is False
    assert result.execution_status == "not_found"

    with pytest.raises(ValidationError):
        await resume_market_research(
            "nonexistent-thread-1",
            {"decision": "approve"},
            provider=provider,
            llm=llm,
            settings=settings,
        )

    with pytest.raises(ValidationError):
        await get_market_research_status(
            "bad thread id!",
            provider=provider,
            llm=llm,
            settings=settings,
        )


@pytest.mark.anyio
async def test_hitl_provider_failure_after_approval(tmp_path: Path) -> None:
    """Provider failure after approval records retrieval_failed cleanly."""

    class FailingAfterApprovalProvider(SpyMockProvider):
        async def search_jobs(
            self, query: JobSearchQuery, *, max_pages: int | None = None
        ) -> JobSearchResult:
            self.search_calls.append(query)
            raise ProviderTimeoutError("Adzuna timed out after approval")

    settings = _sqlite_settings(tmp_path)
    provider = FailingAfterApprovalProvider()
    llm = _build_happy_llm()

    started = await start_market_research(
        "Analyze Python engineers",
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert len(provider.search_calls) == 0

    resumed = await resume_market_research(
        started.thread_id,
        {"decision": "approve"},
        provider=provider,
        llm=llm,
        settings=settings,
    )
    assert resumed.execution_status == "retrieval_failed"
    assert len(provider.search_calls) == 1


@pytest.mark.anyio
async def test_hitl_unavailable_sqlite_path_raises_external_service_error(
    tmp_path: Path,
) -> None:
    """Unwritable/invalid SQLite checkpoint path raises ExternalServiceError."""
    # Point sqlite path to an existing directory to force open failure
    bad_dir = tmp_path / "already_a_dir"
    bad_dir.mkdir()
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="sqlite",
        checkpoint_sqlite_path=str(bad_dir),
    )

    with pytest.raises(ExternalServiceError):
        await start_market_research(
            "Analyze Python engineers",
            provider=SpyMockProvider(),
            llm=_build_happy_llm(),
            settings=settings,
        )
