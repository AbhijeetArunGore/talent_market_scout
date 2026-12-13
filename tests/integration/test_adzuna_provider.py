"""Mocked HTTPX integration tests for AdzunaJobProvider."""

from typing import Any

import httpx
import pytest
from tests.fixtures.adzuna_fixtures import (
    SYNTHETIC_ADZUNA_PAGE_1,
    SYNTHETIC_ADZUNA_PAGE_2,
)

from talent_scout.providers.jobs.adzuna import AdzunaJobProvider
from talent_scout.providers.jobs.exceptions import (
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from talent_scout.providers.jobs.schemas import JobSearchQuery


@pytest.mark.anyio
async def test_adzuna_provider_paginates_and_deduplicates() -> None:
    """Verify multi-page retrieval, parameter mapping, deduplication, and provenance."""
    captured_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_urls.append(str(request.url))
        if request.url.path.endswith("/search/1"):
            return httpx.Response(
                200,
                json={"count": 42, "results": SYNTHETIC_ADZUNA_PAGE_1},
            )
        if request.url.path.endswith("/search/2"):
            return httpx.Response(
                200,
                json={"count": 42, "results": SYNTHETIC_ADZUNA_PAGE_2},
            )
        return httpx.Response(200, json={"count": 42, "results": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AdzunaJobProvider(
            app_id="test-id",
            app_key="test-key",
            client=client,
            backoff_base=0.0,
        )
        query = JobSearchQuery(
            job_title="Python Developer",
            location="Bangalore",
            country="in",
            results_per_page=2,
        )
        result = await provider.search_jobs(query, max_pages=3)

    assert len(captured_urls) == 3 or len(captured_urls) == 2
    assert "what=Python+Developer" in captured_urls[0]
    assert "where=Bangalore" in captured_urls[0]
    assert result.provenance.provider == "adzuna"
    assert result.provenance.provider_reported_count == 42
    assert result.provenance.retrieved_count == 4
    assert result.provenance.unique_count == 3
    assert result.provenance.status == "success"
    assert [p.source_job_id for p in result.postings] == ["adz-1001", "adz-1002", "adz-1003"]


@pytest.mark.anyio
async def test_adzuna_provider_empty_results() -> None:
    """Empty search returns empty status and warning."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"count": 0, "results": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AdzunaJobProvider(
            app_id="test-id",
            app_key="test-key",
            client=client,
        )
        result = await provider.search_jobs(JobSearchQuery(job_title="Rare Role"))

    assert result.postings == []
    assert result.provenance.status == "empty"
    assert result.provenance.unique_count == 0
    assert result.warnings


@pytest.mark.anyio
async def test_adzuna_provider_auth_error_does_not_retry() -> None:
    """HTTP 401/403 raises ProviderAuthError immediately without retrying."""
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(401, json={"error": "unauthorized"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AdzunaJobProvider(
            app_id="bad-id",
            app_key="bad-key",
            max_retries=3,
            backoff_base=0.0,
            client=client,
        )
        with pytest.raises(ProviderAuthError):
            await provider.search_jobs(JobSearchQuery(job_title="Python Developer"))

    assert attempts == 1


@pytest.mark.anyio
async def test_adzuna_provider_rate_limit_retries_and_recovers() -> None:
    """HTTP 429 retries honoring Retry-After and succeeds when subsequent call returns 200."""
    attempts = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"count": 1, "results": [SYNTHETIC_ADZUNA_PAGE_1[0]]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AdzunaJobProvider(
            app_id="test-id",
            app_key="test-key",
            max_retries=2,
            backoff_base=0.0,
            client=client,
        )
        result = await provider.search_jobs(JobSearchQuery(job_title="Python Developer"))

    assert attempts == 2
    assert result.provenance.unique_count == 1


@pytest.mark.anyio
async def test_adzuna_provider_rate_limit_exhausted() -> None:
    """Raise ProviderRateLimitError after exhausting retries on HTTP 429."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "0"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AdzunaJobProvider(
            app_id="test-id",
            app_key="test-key",
            max_retries=1,
            backoff_base=0.0,
            client=client,
        )
        with pytest.raises(ProviderRateLimitError):
            await provider.search_jobs(JobSearchQuery(job_title="Python Developer"))


@pytest.mark.anyio
async def test_adzuna_provider_timeout_retries_then_raises() -> None:
    """Timeouts retry up to max_retries then raise ProviderTimeoutError."""
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timed out", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AdzunaJobProvider(
            app_id="test-id",
            app_key="test-key",
            max_retries=2,
            backoff_base=0.0,
            client=client,
        )
        with pytest.raises(ProviderTimeoutError):
            await provider.search_jobs(JobSearchQuery(job_title="Python Developer"))

    assert attempts == 3


@pytest.mark.anyio
async def test_adzuna_provider_invalid_json_raises_response_error() -> None:
    """Malformed JSON payload raises ProviderResponseError."""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AdzunaJobProvider(
            app_id="test-id",
            app_key="test-key",
            client=client,
        )
        with pytest.raises(ProviderResponseError):
            await provider.search_jobs(JobSearchQuery(job_title="Python Developer"))


@pytest.mark.anyio
async def test_adzuna_provider_partial_invalid_records() -> None:
    """Records failing normalization are counted as invalid without failing valid ones."""
    records: list[dict[str, Any]] = [
        SYNTHETIC_ADZUNA_PAGE_1[0],
        {"id": "bad-1", "title": "   "},  # Invalid blank title
    ]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"count": 2, "results": records})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = AdzunaJobProvider(
            app_id="test-id",
            app_key="test-key",
            client=client,
        )
        result = await provider.search_jobs(JobSearchQuery(job_title="Python Developer"))

    assert result.provenance.status == "partial"
    assert result.provenance.valid_count == 1
    assert result.provenance.invalid_count == 1
    assert len(result.postings) == 1
