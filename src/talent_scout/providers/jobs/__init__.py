"""Job provider interfaces, implementations, and schemas."""

from talent_scout.providers.jobs.adzuna import AdzunaJobProvider
from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.providers.jobs.exceptions import (
    JobProviderError,
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from talent_scout.providers.jobs.mock import MockJobProvider
from talent_scout.providers.jobs.schemas import (
    JobPosting,
    JobSearchQuery,
    JobSearchResult,
    RawJobPage,
    SearchProvenance,
)

__all__ = [
    "AdzunaJobProvider",
    "BaseJobProvider",
    "JobPosting",
    "JobProviderError",
    "JobSearchQuery",
    "JobSearchResult",
    "MockJobProvider",
    "ProviderAuthError",
    "ProviderRateLimitError",
    "ProviderResponseError",
    "ProviderTimeoutError",
    "RawJobPage",
    "SearchProvenance",
]
