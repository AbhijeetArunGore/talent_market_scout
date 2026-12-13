"""Synthetic benchmark for deterministic analytics and deduplication.

Note: Uses synthetic data only; results measure local CPU/memory scaling,
not production API or LLM inference latency.
"""

import time
import tracemalloc
from datetime import UTC, datetime, timedelta

from talent_scout.agent.schemas import JobSkillExtraction, SkillSignal
from talent_scout.analysis.pipeline import run_intelligence_pipeline
from talent_scout.providers.jobs.normalization import deduplicate_postings
from talent_scout.providers.jobs.schemas import JobPosting


def _make_synthetic_dataset(n: int) -> tuple[list[JobPosting], list[JobSkillExtraction]]:
    now = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
    cities = ["Bangalore, Karnataka", "Pune, Maharashtra", "Hyderabad, Telangana"]
    skills_pool = ["Python", "FastAPI", "PostgreSQL", "Docker", "AWS", "LangGraph", "RAG"]

    postings: list[JobPosting] = []
    extractions: list[JobSkillExtraction] = []
    for i in range(n):
        pid = f"synthetic:{i}"
        postings.append(
            JobPosting(
                id=pid,
                source="synthetic",
                source_job_id=str(i),
                title=f"AI Engineer {i % 10}",
                company=f"Company {i % 25}",
                location=cities[i % len(cities)],
                country="in",
                description="Python FastAPI PostgreSQL Docker AWS",
                salary_min=1200000 + (i % 10) * 100000,
                salary_max=1800000 + (i % 10) * 100000,
                salary_currency="INR",
                salary_period="annual",
                salary_is_predicted=(i % 3 == 0),
                created_at=now - timedelta(days=i % 95),
                retrieved_at=now,
                employment_type="full_time / permanent",
            )
        )
        extractions.append(
            JobSkillExtraction(
                job_id=pid,
                skills=[
                    SkillSignal(name=skills_pool[i % len(skills_pool)], category="other"),
                    SkillSignal(name=skills_pool[(i + 1) % len(skills_pool)], category="other"),
                    SkillSignal(name=skills_pool[(i + 2) % len(skills_pool)], category="other"),
                ],
                experience_years_min=2 + (i % 6),
            )
        )
    return postings, extractions


def main() -> None:
    """Run synthetic benchmarks at 100, 500, 1000, and 5000 postings."""
    ref = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
    for size in (100, 500, 1000, 5000):
        postings, extractions = _make_synthetic_dataset(size)

        tracemalloc.start()
        t0 = time.perf_counter()
        unique = deduplicate_postings(postings)
        t1 = time.perf_counter()
        _ = run_intelligence_pipeline(unique, extractions, reference_time=ref)
        t2 = time.perf_counter()
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        dedup_ms = (t1 - t0) * 1000.0
        analytics_ms = (t2 - t1) * 1000.0
        total_ms = (t2 - t0) * 1000.0
        rps = size / (t2 - t0) if (t2 - t0) > 0 else 0.0
        peak_mb = peak_bytes / (1024 * 1024)
        print(
            f"n={size:4d} | dedup={dedup_ms:6.2f}ms | analytics={analytics_ms:7.2f}ms | "
            f"total={total_ms:7.2f}ms | {rps:9.1f} rec/s | peak_mem={peak_mb:.2f}MB"
        )


if __name__ == "__main__":
    main()
