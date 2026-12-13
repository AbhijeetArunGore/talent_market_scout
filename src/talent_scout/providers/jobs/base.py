"""Abstract interface for job data providers."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from datetime import datetime

from talent_scout.providers.jobs.schemas import (
    JobPosting,
    JobSearchQuery,
    JobSearchResult,
    RawJobPage,
)


class BaseJobProvider(ABC):
    """Abstract base class for legitimate job-posting providers."""

    provider_name: str

    @abstractmethod
    async def fetch_page(self, query: JobSearchQuery, page: int) -> RawJobPage:
        """Retrieve a single raw page of job postings from the provider."""

    @abstractmethod
    def normalize_record(
        self,
        raw_record: dict[str, object],
        *,
        country: str,
        retrieved_at: datetime,
    ) -> JobPosting:
        """Normalize a single provider-specific record into a canonical JobPosting."""

    @abstractmethod
    async def search_jobs(
        self,
        query: JobSearchQuery,
        *,
        max_pages: int | None = None,
    ) -> JobSearchResult:
        """Search jobs across one or more pages, normalize, and deduplicate."""

    def normalize_page(
        self,
        raw_page: RawJobPage,
    ) -> tuple[list[JobPosting], int]:
        """Normalize all records in a raw page, counting invalid records separately."""
        normalized: list[JobPosting] = []
        invalid_count = 0
        for record in raw_page.records:
            try:
                normalized.append(
                    self.normalize_record(
                        record,
                        country=raw_page.country,
                        retrieved_at=raw_page.retrieved_at,
                    )
                )
            except ValueError:
                invalid_count += 1
        return normalized, invalid_count

    @staticmethod
    def deduplicate_postings(postings: Sequence[JobPosting]) -> list[JobPosting]:
        """Deduplicate postings while preserving order."""
        from talent_scout.providers.jobs.normalization import deduplicate_postings

        return deduplicate_postings(postings)
