# Data Quality Assessment

`assess_data_quality` (`src/talent_scout/analysis/data_quality.py`) quantifies completeness and exclusions without silently dropping records:

- Tracks `total_retrieved_records`, `unique_records`, `duplicate_count`, and `duplicate_rate_pct`.
- Separates **missing** fields (`missing_company`, `missing_location`, `missing_description`, `missing_salary`, `missing_created_at`) from **invalid** fields (`invalid_salary` when bounds exist without currency, `invalid_source_url`).
- Records explicit `excluded_records_by_reason` counts (`schema_validation_failed`, `duplicate_posting`, `missing_salary_for_compensation`, `missing_currency_for_compensation`).
