"""Deterministic market analytics computed strictly from validated JobPosting records."""

from collections import Counter, defaultdict
from collections.abc import Sequence
from statistics import median

from talent_scout.agent.schemas import (
    JobSkillExtraction,
    MarketMetrics,
    SalaryGroupStats,
)
from talent_scout.analysis.skills import aggregate_skill_metrics
from talent_scout.providers.jobs.schemas import JobPosting


def _posting_salary_midpoint(posting: JobPosting) -> float | None:
    """Compute representative posting salary from valid min/max bounds."""
    if posting.salary_min is not None and posting.salary_max is not None:
        return (posting.salary_min + posting.salary_max) / 2.0
    if posting.salary_min is not None:
        return posting.salary_min
    if posting.salary_max is not None:
        return posting.salary_max
    return None


def compute_market_metrics(
    postings: Sequence[JobPosting],
    extractions: Sequence[JobSkillExtraction],
    *,
    total_retrieved_postings: int | None = None,
) -> MarketMetrics:
    """Compute all quantitative market metrics deterministically in Python."""
    unique_count = len(postings)
    retrieved_total = (
        total_retrieved_postings if total_retrieved_postings is not None else unique_count
    )

    if unique_count == 0:
        return MarketMetrics(
            total_retrieved_postings=retrieved_total,
            unique_postings=0,
            missing_salary_rate_pct=100.0,
            description_coverage_pct=0.0,
        )

    location_counter: Counter[str] = Counter()
    company_counter: Counter[str] = Counter()
    employment_counter: Counter[str] = Counter()
    with_description = 0

    salary_buckets: dict[tuple[str, str, bool | None], list[tuple[str, float]]] = defaultdict(list)
    postings_with_salary = 0

    for posting in postings:
        if posting.location:
            location_counter[posting.location] += 1
        if posting.company:
            company_counter[posting.company] += 1
        if posting.employment_type:
            employment_counter[posting.employment_type] += 1
        if posting.description:
            with_description += 1

        midpoint = _posting_salary_midpoint(posting)
        if midpoint is not None and posting.salary_currency:
            postings_with_salary += 1
            key = (
                posting.salary_currency,
                posting.salary_period,
                posting.salary_is_predicted,
            )
            salary_buckets[key].append((posting.id, midpoint))

    salary_groups: list[SalaryGroupStats] = []
    for (currency, period, is_predicted), entries in sorted(
        salary_buckets.items(),
        key=lambda item: (item[0][0], item[0][1], str(item[0][2])),
    ):
        values = [val for _, val in entries]
        job_ids = [jid for jid, _ in entries]
        salary_groups.append(
            SalaryGroupStats(
                currency=currency,
                period=period,
                is_predicted=is_predicted,
                sample_size=len(values),
                min_salary=round(min(values), 2),
                max_salary=round(max(values), 2),
                median_salary=round(float(median(values)), 2),
                supporting_job_ids=sorted(job_ids),
            )
        )

    missing_salary_rate = round(((unique_count - postings_with_salary) / unique_count) * 100.0, 2)
    description_coverage = round((with_description / unique_count) * 100.0, 2)

    skill_frequencies, top_combinations = aggregate_skill_metrics(
        extractions, total_unique_postings=unique_count
    )

    experience_mentions = sum(
        1
        for ext in extractions
        if ext.experience_years_min is not None or ext.experience_years_max is not None
    )

    return MarketMetrics(
        total_retrieved_postings=retrieved_total,
        unique_postings=unique_count,
        location_counts=dict(location_counter.most_common()),
        company_counts=dict(company_counter.most_common()),
        employment_type_counts=dict(employment_counter.most_common()),
        skill_frequencies=skill_frequencies,
        top_skill_combinations=top_combinations,
        salary_sample_size=postings_with_salary,
        missing_salary_rate_pct=missing_salary_rate,
        salary_groups=salary_groups,
        experience_mentions_count=experience_mentions,
        description_coverage_pct=description_coverage,
    )
