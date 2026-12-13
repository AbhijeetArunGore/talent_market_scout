"""LangChain-compatible job search tool backed by BaseJobProvider."""

import math
from typing import Any

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field, field_validator

from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.providers.jobs.schemas import JobSearchQuery


class JobSearchToolInput(BaseModel):
    """Typed input schema for the LangChain search_jobs tool."""

    job_title: str = Field(
        min_length=1,
        max_length=200,
        description="Target job title to search for, e.g. 'Senior Python Developer'.",
    )
    location: str | None = Field(
        default=None,
        max_length=200,
        description="Target city or region, e.g. 'Bangalore'.",
    )
    country: str = Field(
        default="in",
        min_length=2,
        max_length=2,
        description="Two-letter ISO country code supported by the provider, e.g. 'in'.",
    )
    keywords: list[str] = Field(
        default_factory=list,
        description="Optional additional keywords such as 'FastAPI' or 'PostgreSQL'.",
    )
    result_limit: int = Field(
        default=50,
        ge=1,
        le=250,
        description="Maximum number of job postings to retrieve across paginated calls.",
    )

    @field_validator("country")
    @classmethod
    def normalize_country(cls, value: str) -> str:
        """Normalize country code to lowercase ISO alpha-2."""
        normalized = value.strip().lower()
        if not normalized.isalpha() or len(normalized) != 2:
            raise ValueError("country must be a 2-letter alphabetic ISO code.")
        return normalized


def create_job_search_tool(
    provider: BaseJobProvider,
    *,
    default_results_per_page: int = 50,
    max_pages: int = 5,
) -> BaseTool:
    """Create a LangChain @tool bound to a BaseJobProvider instance."""

    @tool("search_jobs", args_schema=JobSearchToolInput)
    async def search_jobs(
        job_title: str,
        location: str | None = None,
        country: str = "in",
        keywords: list[str] | None = None,
        result_limit: int = 50,
    ) -> dict[str, Any]:
        """Search real job postings and return normalized records with provenance."""
        per_page = min(default_results_per_page, max(1, min(result_limit, 50)))
        pages_needed = min(max_pages, max(1, math.ceil(result_limit / per_page)))

        query = JobSearchQuery(
            job_title=job_title,
            location=location,
            country=country,
            keywords=keywords or [],
            page=1,
            results_per_page=per_page,
        )
        result = await provider.search_jobs(query, max_pages=pages_needed)
        if len(result.postings) > result_limit:
            result.postings = result.postings[:result_limit]
        return result.model_dump(mode="json")

    return search_jobs
