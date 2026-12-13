# Analytics Pipeline Architecture & Benchmarks

## Sequential vs. Parallel Execution Decision

`run_intelligence_pipeline` (`src/talent_scout/analysis/pipeline.py`) executes deterministically in sequence:
1. `assess_data_quality`
2. `analyze_compensation`
3. `analyze_recency`
4. `aggregate_skill_metrics` & `analyze_skill_cooccurrence`
5. `analyze_experience_and_employment`
6. `analyze_geography` & `analyze_employers`
7. `compare_skills` & `compare_cities`
8. `assess_confidence` & `generate_deterministic_insights`

### Measured Synthetic Benchmarks (`scripts/benchmark_analytics.py`)

| Dataset Size (Synthetic) | Deduplication | Analytics Pipeline | Total Time | Throughput | Peak Memory |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 100 postings | 0.79 ms | 43.22 ms | 44.00 ms | 2,272.6 rec/s | 0.13 MB |
| 500 postings | 7.01 ms | 189.27 ms | 196.28 ms | 2,547.4 rec/s | 0.39 MB |
| 1,000 postings | 4.28 ms | 264.69 ms | 268.97 ms | 3,717.9 rec/s | 0.82 MB |
| 5,000 postings | 17.95 ms | 2,129.76 ms | 2,147.71 ms | 2,328.1 rec/s | 4.03 MB |

*Note: Measured on synthetic records in local Python 3.12; does not represent production Adzuna network I/O or Ollama inference latency.* Because deterministic Python analytics process 5,000 postings in ~2.15s with 4 MB peak memory, LangGraph `Send` parallelism is **not** justified for this stage.
