"""Opt-in live Adzuna API smoke test (skipped unless credentials are present)."""

import os

import pytest

from talent_scout.config.settings import Settings
from talent_scout.providers.jobs.adzuna import AdzunaJobProvider
from talent_scout.providers.jobs.schemas import JobSearchQuery

_HAS_CREDS = bool(os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY"))


@pytest.mark.skipif(
    not _HAS_CREDS,
    reason="Live Adzuna credentials (ADZUNA_APP_ID / ADZUNA_APP_KEY) not configured.",
)
@pytest.mark.anyio
async def test_live_adzuna_india_smoke() -> None:
    """Verify live Adzuna India endpoint returns normalized postings."""
    settings = Settings()
    async with AdzunaJobProvider.from_settings(settings) as provider:
        result = await provider.search_jobs(
            JobSearchQuery(
                job_title="Python Developer",
                location="Bangalore",
                country="in",
                results_per_page=5,
            ),
            max_pages=1,
        )

    assert result.provenance.provider == "adzuna"
    assert result.provenance.pages_fetched == 1
