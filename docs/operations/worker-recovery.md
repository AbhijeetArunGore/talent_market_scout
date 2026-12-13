# Worker Recovery & Runbook

- **Start standalone worker:** `uv run python -m talent_scout.worker` (set `WORKER_EMBEDDED_IN_API=false` on the API when running standalone workers).
- **Crash recovery:** Expired `claimed` leases (`lease_expires_at <= now`) are automatically reclaimed on the next `claim_next_execution` poll.
- **Retries & Dead-Letter:** Transient errors (`ProviderRateLimitError`, `ProviderTimeoutError`, `LLMConnectionError`) schedule `retry_scheduled` with exponential backoff + jitter up to `WORKER_MAX_ATTEMPTS`; permanent errors (`ProviderAuthError`, `ValidationError`) or exhausted retries transition to `dead_letter`.
