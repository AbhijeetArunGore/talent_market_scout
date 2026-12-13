# Report Status & Abstention Policy

`determine_report_status` (`src/talent_scout/reporting/builder.py`) classifies every brief into an explicit `ReportStatus`:

- **`INSUFFICIENT_EVIDENCE`**: `unique_records == 0` or `unique_records < REPORT_MIN_POSTINGS_SUFFICIENT` (default `1`). Skips LLM narrative generation entirely and emits an abstained brief.
- **`PARTIAL`**: `unique_records < REPORT_MIN_POSTINGS_COMPLETE` (default `5`), partial provider failure warning, zero valid salary observations, or `missing_description_rate_pct > 50%`.
- **`COMPLETE`**: All minimum evidence thresholds satisfied.
- **`GENERATION_FAILED` / `RESEARCH_REJECTED`**: Terminal failure or human rejection states.
