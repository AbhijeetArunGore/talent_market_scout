"""Integration tests for the LangChain search_jobs tool using MockJobProvider."""

import pytest
from pydantic import ValidationError
from tests.fixtures.adzuna_fixtures import (
    SYNTHETIC_ADZUNA_PAGE_1,
    SYNTHETIC_ADZUNA_PAGE_2,
)

from talent_scout.agent.tools.job_search import JobSearchToolInput, create_job_search_tool
from talent_scout.providers.jobs.mock import MockJobProvider


def test_job_search_tool_input_validation() -> None:
    """Validate typed LangChain tool input schema."""
    valid = JobSearchToolInput(
        job_title="Senior Python Developer",
        location="Bangalore",
        country="IN",
        keywords=["FastAPI"],
        result_limit=20,
    )
    assert valid.country == "in"

    with pytest.raises(ValidationError):
        JobSearchToolInput(job_title="Python Developer", result_limit=0)


@pytest.mark.anyio
async def test_search_jobs_tool_executes_with_mock_provider() -> None:
    """Invoke the LangChain @tool against MockJobProvider and verify output."""
    provider = MockJobProvider(
        records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2],
        provider_reported_count=4,
    )
    tool = create_job_search_tool(provider, default_results_per_page=2, max_pages=3)

    assert tool.name == "search_jobs"
    assert tool.args_schema is JobSearchToolInput

    output = await tool.ainvoke(
        {
            "job_title": "Python Developer",
            "location": "Bangalore",
            "country": "in",
            "keywords": ["FastAPI"],
            "result_limit": 3,
        }
    )

    assert output["provenance"]["provider"] == "mock"
    assert output["provenance"]["unique_count"] == 3
    assert len(output["postings"]) == 3
    assert output["postings"][0]["source"] == "mock"
