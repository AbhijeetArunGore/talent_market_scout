# Job Data Acquisition Pipeline

## Architecture

Data acquisition is decoupled from AI orchestration behind `BaseJobProvider`:

```text
JobSearchQuery
  -> BaseJobProvider (AdzunaJobProvider / MockJobProvider)
  -> RawJobPage (per-page HTTP retrieval with retry & backoff)
  -> normalize_adzuna_record (HTML cleanup, validation, provenance)
  -> deduplicate_postings (source + source_job_id, fallback SHA-256)
  -> JobSearchResult (postings + SearchProvenance + warnings)
```

## Provenance & Count Accounting

`SearchProvenance` explicitly separates:
- `provider_reported_count`: Total matches reported by the provider's search index.
- `retrieved_count`: Total raw records fetched across `pages_fetched`.
- `valid_count`: Records passing `JobPosting` schema validation.
- `invalid_count`: Records rejected during normalization.
- `unique_count`: Records remaining after deterministic deduplication.

These counts measure retrieved search samples and are never presented as total market employment.

## LangChain Tool Boundary

`create_job_search_tool(provider)` (`src/talent_scout/agent/tools/job_search.py`) exposes a typed `search_jobs` LangChain `@tool` (`JobSearchToolInput`) that translates `result_limit` into bounded paginated calls on the injected `BaseJobProvider`.
