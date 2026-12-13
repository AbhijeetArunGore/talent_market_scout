# Agent Error Handling Strategy

## Bounded Execution

`run_market_research` enforces:
- `recursion_limit = settings.agent_max_iterations` on LangGraph execution.
- `asyncio.wait_for(..., timeout=settings.agent_execution_timeout)` around the full graph invocation.
- `settings.agent_max_search_queries` and `settings.agent_max_jobs` to bound provider calls and memory.

## Failure Modes & Recovery

1. **Invalid User Request:** `analyze_request` sets `execution_status="request_rejected"` and routes directly to `END` without invoking providers.
2. **Partial Provider Failure:** If one search query fails (`JobProviderError`) while another succeeds, `retrieve_jobs` records a warning and continues with the successful postings.
3. **Complete Provider Failure / Zero Results:** Routes to `END` with `retrieval_failed` or `no_jobs_found` without fabricating postings.
4. **Ollama Unreachable / Timeout / Invalid JSON:** `OllamaLLMClient` raises `LLMConnectionError` or `LLMResponseError`; nodes catch `LLMError`, log with `request_id` (no secrets or stack traces leaked to callers), and route to `END` with `execution_status="failed"`.
5. **Report Validation Failure:** `validate_report` verifies Pydantic integrity, `unique_postings` consistency, and that all cited `job_id`s exist in `retrieved_jobs`. Invalid citations fail the run rather than returning fabricated evidence.
