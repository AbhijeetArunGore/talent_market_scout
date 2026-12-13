# Confidence Policy

`assess_confidence` (`src/talent_scout/analysis/confidence.py`) evaluates six transparent dimensions (`0.0` to `1.0`):

| Dimension | Weight | Measurement |
| :--- | :--- | :--- |
| `sample_adequacy` | 0.25 | `min(1.0, unique_records / confidence_min_sample_strong)` (default `50`) |
| `data_completeness` | 0.20 | `1.0 - avg(missing_company, missing_location, missing_description) / 100` |
| `source_coverage` | 0.15 | `1.0 - invalid_source_url_rate / 100` |
| `extraction_coverage` | 0.15 | `len(extractions) / unique_records` |
| `temporal_coverage` | 0.10 | `created_at_coverage_pct / 100` |
| `compensation_reliability` | 0.15 | `(observed_salary_pct + 0.3 * predicted_salary_pct) / 100` |

## Threshold Labels

- `< 0.25`: `Insufficient evidence`
- `< 0.50`: `Limited evidence`
- `< 0.75`: `Moderate evidence`
- `>= 0.75`: `Stronger descriptive evidence`

Confidence reflects retrieved sample quality, never statistical representativeness of the entire labor market.
