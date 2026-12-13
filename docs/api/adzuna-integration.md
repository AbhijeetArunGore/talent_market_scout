# Adzuna API Integration Contract

## Overview

`AdzunaJobProvider` (`src/talent_scout/providers/jobs/adzuna.py`) integrates with the official Adzuna Jobs Search REST API behind the `BaseJobProvider` interface.

## Endpoint & Authentication

- **Endpoint:** `GET {ADZUNA_BASE_URL}/jobs/{country}/search/{page}`
  - Default `ADZUNA_BASE_URL`: `https://api.adzuna.com/v1/api`
  - India (`ADZUNA_COUNTRY=in`): `https://api.adzuna.com/v1/api/jobs/in/search/{page}`
  - Page numbers are **1-indexed** (`1, 2, ...`).
- **Authentication:** Passed as query parameters `app_id` and `app_key` (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`). Credentials are stored as `SecretStr` and never logged.

## Supported Search Parameters

| Internal (`JobSearchQuery`) | Adzuna Query Param | Notes |
| :--- | :--- | :--- |
| `job_title` + `keywords` | `what` | Space-joined search terms |
| `location` | `where` | City or region (e.g., `Bangalore`) |
| `results_per_page` | `results_per_page` | Bounded `1..50` |
| `salary_min` / `salary_max` | `salary_min` / `salary_max` | Optional numeric bounds |
| `sort_by` | `sort_by` | `date` or `salary` (omitted for default relevance) |
| `full_time` | `full_time=1` | Applied when `True` |
| `permanent` | `permanent=1` | Applied when `True` |

## Response Fields & Known Limitations

- **Snippet Descriptions:** Adzuna's search endpoint returns description snippets/excerpts rather than guaranteed full job descriptions. Downstream skill extraction must account for snippet coverage limits.
- **Predicted vs. Disclosed Salary:** `salary_is_predicted` (`"0"` / `"1"`) distinguishes employer-disclosed compensation from Adzuna's ML-estimated compensation. Both are preserved separately; `salary_period` is recorded as `"unknown"` because the search endpoint does not return an explicit period field.
- **Currency:** Mapped from documented country endpoints (e.g., `in` → `INR`) only when `salary_min` or `salary_max` is present.

## Resilience & Error Handling

- **HTTP 401 / 403:** Raises `ProviderAuthError` immediately without retrying.
- **HTTP 429:** Raises `ProviderRateLimitError`; retries up to `ADZUNA_MAX_RETRIES`, honoring `Retry-After` when present or falling back to exponential backoff.
- **Timeouts & HTTP 5xx:** Retries with exponential backoff (`backoff_base * 2**attempt`), then raises `ProviderTimeoutError` or `ProviderResponseError`.
- **Malformed JSON / Schema:** Raises `ProviderResponseError` if the payload is not a JSON object with a `results` list; individual invalid records increment `provenance.invalid_count` without failing valid records.
