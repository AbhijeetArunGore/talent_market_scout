# Analytics Methodology & Evidence Lineage

## Core Principle

All quantitative market statistics are computed deterministically in Python (`src/talent_scout/analysis/`). The LLM is used strictly for language interpretation, planning, structured extraction, and narrative explanation—never for calculating counts, percentages, or salary quartiles.

## Evidence Lineage

Every `DeterministicInsight` and metric preserves:
- Exact `denominator` (`unique_records`).
- `supporting_job_ids` linking back to canonical `JobPosting.id` (`{source}:{source_job_id}`).
- `evidence_urls` linking back to `JobPosting.source_url`.

## Historical Data & Adzuna Terms

- **Historical Endpoint:** Adzuna provides `GET /v1/api/jobs/{country}/history` (supporting `in` for India) returning monthly average salary series (`month: {"YYYY-MM": float}`). It is **separate** from the search endpoint and is not queried in Phase 5; snapshot recency is never misrepresented as a historical hiring trend.
- **Licensing & Attribution:** Adzuna's free tier is for evaluation, testing, and personal/academic research (requiring *"The Adzuna API"* attribution + link to `http://www.adzuna.in/`). Commercial/corporate use is limited to a 14-day evaluation trial; ongoing commercial aggregation requires a written license agreement.
