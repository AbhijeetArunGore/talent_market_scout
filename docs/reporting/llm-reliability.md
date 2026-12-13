# LLM Reliability, Bounded Retries & Fallback

`generate_reliable_market_brief` (`src/talent_scout/reporting/generator.py`) enforces:

1. **Strict Fact Separation:** All numbers, counts, salaries, and confidence scores are assembled deterministically before invoking the LLM. The LLM only generates `BriefNarrativeDraft` (`extra="forbid"`).
2. **Transport vs. Validation Retries:**
   - `LLMConnectionError` (Ollama unreachable/timeout) is **not** retried in the validation loop; it immediately triggers the deterministic fallback (`failure_category="llm_unavailable"`).
   - `LLMResponseError` / `ValidationError` / unknown `cited_job_ids` retry up to `REPORT_MAX_LLM_RETRIES` (default `2`), passing sanitized validation feedback on each retry.
3. **Deterministic Fallback:** When retries are exhausted or LLM is unavailable, `build_deterministic_fallback_summary` populates `executive_summary` (`is_fallback_narrative=True`) and `generation_audit.fallback_used=True`.
