# Failure Modes & Mitigations

| Failure Scenario | Behaviour |
| :--- | :--- |
| **PostgreSQL unavailable** | API returns HTTP `502` (`ExternalServiceError`), increments `db_failures_total`, never marks runs completed. |
| **Redis unavailable** | Cache falls back to DB; rate limiter either fails closed (`503`) or falls back to local window per `RATE_LIMIT_FAIL_CLOSED`. |
| **Worker crash** | `lease_expires_at` expires; another worker reclaims and resumes the LangGraph checkpoint. |
| **Report persistence fails** | Execution is not marked `completed`; retryable failure allows recovery without silent report loss. |
| **API restart** | `research_runs`, `market_reports`, and checkpoints survive in DB; fresh API serves history & reports. |
