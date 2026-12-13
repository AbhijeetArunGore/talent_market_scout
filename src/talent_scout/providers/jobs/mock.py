"""Deterministic mock job provider for offline unit and integration testing."""

from datetime import UTC, datetime
from typing import Any

from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.providers.jobs.normalization import (
    deduplicate_postings,
    normalize_adzuna_record,
)
from talent_scout.providers.jobs.schemas import (
    JobPosting,
    JobSearchQuery,
    JobSearchResult,
    RawJobPage,
    SearchProvenance,
)


class MockJobProvider(BaseJobProvider):
    """In-memory deterministic job provider using Adzuna-shaped fixture records."""

    provider_name = "mock"

    def __init__(
        self,
        records: list[dict[str, Any]] | None = None,
        *,
        provider_reported_count: int | None = None,
    ) -> None:
        self._records: list[dict[str, Any]] = list(records or [])
        self._provider_reported_count = (
            provider_reported_count if provider_reported_count is not None else len(self._records)
        )

    async def fetch_page(self, query: JobSearchQuery, page: int) -> RawJobPage:
        """Return a sliced page of fixture records."""
        start = (page - 1) * query.results_per_page
        end = start + query.results_per_page
        page_records = self._records[start:end]
        return RawJobPage(
            provider=self.provider_name,
            page=page,
            country=query.country,
            provider_reported_count=self._provider_reported_count,
            records=page_records,
            retrieved_at=datetime.now(UTC),
        )

    def normalize_record(
        self,
        raw_record: dict[str, Any],
        *,
        country: str,
        retrieved_at: datetime,
    ) -> JobPosting:
        """Normalize a fixture record into a canonical JobPosting."""
        return normalize_adzuna_record(
            raw_record,
            country=country,
            retrieved_at=retrieved_at,
            source=self.provider_name,
        )

    async def search_jobs(
        self,
        query: JobSearchQuery,
        *,
        max_pages: int | None = None,
    ) -> JobSearchResult:
        """Execute a deterministic paginated search over fixture records."""
        pages_to_fetch = max(1, max_pages or 1)
        all_postings: list[JobPosting] = []
        warnings: list[str] = []
        retrieved_count = 0
        invalid_count = 0
        pages_fetched = 0
        started_at = datetime.now(UTC)

        for offset in range(pages_to_fetch):
            current_page = query.page + offset
            raw_page = await self.fetch_page(query, current_page)
            pages_fetched += 1
            retrieved_count += len(raw_page.records)
            page_postings, page_invalid = self.normalize_page(raw_page)
            all_postings.extend(page_postings)
            invalid_count += page_invalid
            if len(raw_page.records) < query.results_per_page:
                break

        unique_postings = deduplicate_postings(all_postings)
        status: str = "success"
        if not unique_postings:
            status = "empty"
            warnings.append("No matching job postings were returned for this query.")
        elif invalid_count > 0:
            status = "partial"
            warnings.append(
                f"{invalid_count} retrieved record(s) failed schema validation and were excluded."
            )

        provenance = SearchProvenance(
            provider=self.provider_name,
            country=query.country,
            query=query.model_dump(exclude_none=True),
            pages_requested=pages_to_fetch,
            pages_fetched=pages_fetched,
            retrieved_at=started_at,
            status=status,  # type: ignore[arg-type]
            provider_reported_count=self._provider_reported_count,
            retrieved_count=retrieved_count,
            unique_count=len(unique_postings),
            valid_count=len(all_postings),
            invalid_count=invalid_count,
        )

        return JobSearchResult(
            postings=unique_postings,
            provenance=provenance,
            warnings=warnings,
        )
