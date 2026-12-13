# Compensation Methodology

## Strict Isolation Rules

`analyze_compensation` (`src/talent_scout/analysis/compensation.py`) groups postings by `(salary_currency, salary_period, salary_is_predicted)`. It **never**:
- Mixes currencies (e.g., INR and USD).
- Mixes incompatible periods or assumes an unspecified period is annual.
- Mixes employer-disclosed salaries (`salary_is_predicted=False`) with ML-predicted salaries (`salary_is_predicted=True`).

## Posting Representative Salary & Quartiles

- Representative salary per posting: `(salary_min + salary_max) / 2.0` when both bounds are present, or the single available bound.
- **Percentile Method:** Type-7 linear interpolation (`linear_quantile`, equivalent to `numpy.quantile(..., method="linear")`).
- Quartiles (`q1_salary`, `q3_salary`, `iqr_salary`) and Tukey `1.5 * IQR` outlier counts are computed only when `sample_size >= compensation_min_sample_quartiles` (default `4`). Smaller groups return `sufficient_for_distribution=False` with withheld quartiles.
