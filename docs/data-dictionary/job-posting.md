# Job Posting Data Dictionary

Canonical schema: `JobPosting` (`src/talent_scout/providers/jobs/schemas.py`).

| Field | Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `id` | `str` | Yes | Deterministic canonical ID (`{source}:{source_job_id}` or `{source}:hash:{sha256_prefix}`). |
| `source` | `str` | Yes | Provider identifier (e.g., `adzuna`, `mock`). |
| `source_job_id` | `str \| None` | No | Original provider posting ID. |
| `title` | `str` | Yes | HTML-stripped, whitespace-normalized job title. |
| `company` | `str \| None` | No | Hiring employer display name. |
| `location` | `str \| None` | No | Human-readable location string. |
| `country` | `str` | Yes | Lowercase 2-letter ISO country code. |
| `description` | `str \| None` | No | HTML-stripped description (snippet on Adzuna search). |
| `salary_min` | `float \| None` | No | Lower salary bound (non-negative). |
| `salary_max` | `float \| None` | No | Upper salary bound (`>= salary_min`). |
| `salary_currency` | `str \| None` | No | ISO currency code when known for the country and salary is present. |
| `salary_period` | `Literal["annual", "monthly", "hourly", "unknown"]` | Yes | Compensation period; defaults to `"unknown"` unless explicitly evidenced. |
| `salary_is_predicted` | `bool \| None` | No | `True` if estimated by provider ML, `False` if employer-disclosed, `None` if unknown. |
| `source_url` | `HttpUrl \| None` | No | Validated source/redirect URL for evidence traceability. |
| `created_at` | `datetime \| None` | No | Timezone-aware UTC posting creation timestamp. |
| `retrieved_at` | `datetime` | Yes | Timezone-aware UTC retrieval timestamp. |
| `employment_type` | `str \| None` | No | Contract time/type (e.g., `full_time / permanent`). |
| `category` | `str \| None` | No | Job category label. |
| `raw_metadata` | `dict[str, Any]` | No | Safe non-secret provider metadata (coordinates, `location_area`, `category_tag`). |
