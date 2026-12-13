"""Adzuna job search API client and provider implementation."""

import asyncio
from datetime import UTC, datetime
from typing import Any

import httpx

from talent_scout.config.settings import Settings
from talent_scout.observability.logging import get_logger
from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.providers.jobs.exceptions import (
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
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

logger = get_logger(__name__)

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class AdzunaJobProvider(BaseJobProvider):
    """HTTPX-based Adzuna API provider with pagination, retries, and normalization."""

    provider_name = "adzuna"

    def __init__(
        self,
        *,
        app_id: str,
        app_key: str,
        base_url: str = "https://api.adzuna.com/v1/api",
        timeout: float = 15.0,
        max_retries: int = 3,
        backoff_base: float = 0.5,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not app_id.strip() or not app_key.strip():
            raise ProviderAuthError("ADZUNA_APP_ID and ADZUNA_APP_KEY must be configured.")
        self._app_id = app_id.strip()
        self._app_key = app_key.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._external_client = client
        self._owned_client: httpx.AsyncClient | None = None

    @classmethod
    def from_settings(
        cls, settings: Settings, *, client: httpx.AsyncClient | None = None
    ) -> "AdzunaJobProvider":
        """Build an AdzunaJobProvider from application Settings."""
        if not settings.adzuna_app_id or not settings.adzuna_app_key:
            raise ProviderAuthError(
                "Adzuna credentials are missing. Set ADZUNA_APP_ID and ADZUNA_APP_KEY."
            )
        return cls(
            app_id=settings.adzuna_app_id.get_secret_value(),
            app_key=settings.adzuna_app_key.get_secret_value(),
            base_url=settings.adzuna_base_url,
            timeout=settings.adzuna_timeout,
            max_retries=settings.adzuna_max_retries,
            client=client,
        )

    async def _get_client(self) -> httpx.AsyncClient:
        """Return injected HTTPX client or lazily create an owned client."""
        if self._external_client is not None:
            return self._external_client
        if self._owned_client is None:
            self._owned_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout),
                headers={"Accept": "application/json"},
            )
        return self._owned_client

    async def aclose(self) -> None:
        """Close owned HTTPX client resources."""
        if self._owned_client is not None:
            await self._owned_client.aclose()
            self._owned_client = None

    async def __aenter__(self) -> "AdzunaJobProvider":
        return self

    async def __aexit__(self, *_args: object) -> None:
        await self.aclose()

    def _build_url(self, country: str, page: int) -> str:
        return f"{self._base_url}/jobs/{country}/search/{page}"

    def _build_params(self, query: JobSearchQuery) -> dict[str, str | int | float]:
        what_parts = [query.job_title, *query.keywords]
        params: dict[str, str | int | float] = {
            "app_id": self._app_id,
            "app_key": self._app_key,
            "what": " ".join(what_parts),
            "results_per_page": query.results_per_page,
        }
        if query.location:
            params["where"] = query.location
        if query.salary_min is not None:
            params["salary_min"] = query.salary_min
        if query.salary_max is not None:
            params["salary_max"] = query.salary_max
        if query.sort_by in {"date", "salary"}:
            params["sort_by"] = query.sort_by
        if query.full_time is True:
            params["full_time"] = 1
        if query.permanent is True:
            params["permanent"] = 1
        return params

    @staticmethod
    def _parse_retry_after(response: httpx.Response) -> float | None:
        raw = response.headers.get("Retry-After")
        if not raw:
            return None
        try:
            seconds = float(raw.strip())
            return seconds if seconds >= 0.0 else None
        except ValueError:
            return None

    async def _request_with_retry(
        self, url: str, params: dict[str, str | int | float]
    ) -> dict[str, Any]:
        client = await self._get_client()
        last_error: Exception | None = None

        for attempt in range(self._max_retries + 1):
            try:
                response = await client.get(url, params=params)
            except httpx.TimeoutException as exc:
                last_error = ProviderTimeoutError(
                    f"Adzuna request timed out after {self._timeout}s.",
                    details={"url": url, "attempt": attempt + 1},
                )
                if attempt < self._max_retries:
                    delay = self._backoff_base * (2**attempt)
                    logger.warning(
                        "adzuna_timeout_retrying",
                        attempt=attempt + 1,
                        delay_seconds=delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error from exc
            except httpx.RequestError as exc:
                last_error = ProviderResponseError(
                    f"Adzuna network error: {type(exc).__name__}",
                    details={"url": url, "attempt": attempt + 1},
                )
                if attempt < self._max_retries:
                    delay = self._backoff_base * (2**attempt)
                    logger.warning(
                        "adzuna_network_retrying",
                        attempt=attempt + 1,
                        delay_seconds=delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error from exc

            if response.status_code in {401, 403}:
                raise ProviderAuthError(
                    f"Adzuna authentication failed with HTTP {response.status_code}.",
                    details={"status_code": response.status_code},
                )

            if response.status_code == 429:
                retry_after = self._parse_retry_after(response)
                last_error = ProviderRateLimitError(
                    "Adzuna API rate limit exceeded (HTTP 429).",
                    retry_after=retry_after,
                    details={"status_code": 429, "attempt": attempt + 1},
                )
                if attempt < self._max_retries:
                    delay = (
                        retry_after
                        if retry_after is not None
                        else self._backoff_base * (2**attempt)
                    )
                    logger.warning(
                        "adzuna_rate_limited_retrying",
                        attempt=attempt + 1,
                        delay_seconds=delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error

            if response.status_code in _RETRYABLE_STATUS_CODES:
                last_error = ProviderResponseError(
                    f"Adzuna server error HTTP {response.status_code}.",
                    details={"status_code": response.status_code, "attempt": attempt + 1},
                )
                if attempt < self._max_retries:
                    delay = self._backoff_base * (2**attempt)
                    logger.warning(
                        "adzuna_server_error_retrying",
                        status_code=response.status_code,
                        attempt=attempt + 1,
                        delay_seconds=delay,
                    )
                    await asyncio.sleep(delay)
                    continue
                raise last_error

            if response.status_code >= 400:
                raise ProviderResponseError(
                    f"Adzuna request failed with HTTP {response.status_code}.",
                    details={"status_code": response.status_code},
                )

            try:
                payload = response.json()
            except ValueError as exc:
                raise ProviderResponseError(
                    "Adzuna returned invalid JSON.",
                    details={"status_code": response.status_code},
                ) from exc

            if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
                raise ProviderResponseError(
                    "Adzuna response payload is missing the 'results' list.",
                    details={"status_code": response.status_code},
                )

            return payload

        raise last_error or ProviderResponseError("Adzuna request failed after retries.")

    async def fetch_page(self, query: JobSearchQuery, page: int) -> RawJobPage:
        """Fetch a single page from Adzuna without mutating query.page."""
        url = self._build_url(query.country, page)
        params = self._build_params(query)
        retrieved_at = datetime.now(UTC)

        payload = await self._request_with_retry(url, params)
        raw_count = payload.get("count")
        reported_count = int(raw_count) if isinstance(raw_count, int) else None
        records = [item for item in payload["results"] if isinstance(item, dict)]

        return RawJobPage(
            provider=self.provider_name,
            page=page,
            country=query.country,
            provider_reported_count=reported_count,
            records=records,
            retrieved_at=retrieved_at,
        )

    def normalize_record(
        self,
        raw_record: dict[str, Any],
        *,
        country: str,
        retrieved_at: datetime,
    ) -> JobPosting:
        """Normalize a single Adzuna record into a canonical JobPosting."""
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
        """Fetch paginated Adzuna results, normalize, deduplicate, and record provenance."""
        pages_to_fetch = max_pages if max_pages is not None else 1
        pages_to_fetch = max(1, pages_to_fetch)

        all_postings: list[JobPosting] = []
        warnings: list[str] = []
        retrieved_count = 0
        invalid_count = 0
        pages_fetched = 0
        provider_reported_count: int | None = None
        started_at = datetime.now(UTC)

        for offset in range(pages_to_fetch):
            current_page = query.page + offset
            raw_page = await self.fetch_page(query, current_page)
            pages_fetched += 1

            if provider_reported_count is None and raw_page.provider_reported_count is not None:
                provider_reported_count = raw_page.provider_reported_count

            retrieved_count += len(raw_page.records)
            page_postings, page_invalid = self.normalize_page(raw_page)
            all_postings.extend(page_postings)
            invalid_count += page_invalid

            if len(raw_page.records) < query.results_per_page:
                break

        unique_postings = deduplicate_postings(all_postings)
        valid_count = len(all_postings)
        unique_count = len(unique_postings)

        if invalid_count > 0:
            warnings.append(
                f"{invalid_count} retrieved record(s) failed schema validation and were excluded."
            )
        if unique_count == 0:
            warnings.append("No matching job postings were returned for this query.")

        status: str = "success"
        if unique_count == 0:
            status = "empty"
        elif invalid_count > 0:
            status = "partial"

        provenance = SearchProvenance(
            provider=self.provider_name,
            country=query.country,
            query=query.model_dump(exclude_none=True),
            pages_requested=pages_to_fetch,
            pages_fetched=pages_fetched,
            retrieved_at=started_at,
            status=status,  # type: ignore[arg-type]
            provider_reported_count=provider_reported_count,
            retrieved_count=retrieved_count,
            unique_count=unique_count,
            valid_count=valid_count,
            invalid_count=invalid_count,
        )

        logger.info(
            "adzuna_search_completed",
            country=query.country,
            pages_fetched=pages_fetched,
            provider_reported_count=provider_reported_count,
            retrieved_count=retrieved_count,
            unique_count=unique_count,
            invalid_count=invalid_count,
        )

        return JobSearchResult(
            postings=unique_postings,
            provenance=provenance,
            warnings=warnings,
        )
