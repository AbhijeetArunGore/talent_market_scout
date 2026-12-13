"""Descriptive comparative market analysis with explicit sample-size safeguards."""

from collections import defaultdict
from collections.abc import Sequence
from statistics import median

from talent_scout.agent.schemas import JobSkillExtraction
from talent_scout.analysis.compensation import posting_salary_midpoint
from talent_scout.analysis.geography import normalize_city_name
from talent_scout.analysis.schemas import ComparisonGroupMetrics, MarketComparison
from talent_scout.analysis.skills import normalize_skill_name
from talent_scout.providers.jobs.schemas import JobPosting


def _build_group_metrics(
    label: str,
    group_postings: Sequence[JobPosting],
    *,
    denominator: int,
) -> ComparisonGroupMetrics:
    salary_by_currency: dict[str, list[float]] = defaultdict(list)
    for posting in group_postings:
        mid = posting_salary_midpoint(posting)
        if mid is not None and posting.salary_currency and posting.salary_is_predicted is not True:
            salary_by_currency[posting.salary_currency].append(mid)

    medians = {
        curr: round(float(median(vals)), 2) for curr, vals in sorted(salary_by_currency.items())
    }
    n = len(group_postings)
    pct = round((n / denominator) * 100.0, 2) if denominator > 0 else 0.0

    return ComparisonGroupMetrics(
        label=label,
        sample_size=n,
        prevalence_pct=pct,
        median_salary_by_currency=medians,
        supporting_job_ids=sorted(p.id for p in group_postings),
    )


def _compare_subsets(
    *,
    comparison_name: str,
    label_a: str,
    postings_a: Sequence[JobPosting],
    label_b: str,
    postings_b: Sequence[JobPosting],
    denominator: int,
) -> MarketComparison:
    group_a = _build_group_metrics(label_a, postings_a, denominator=denominator)
    group_b = _build_group_metrics(label_b, postings_b, denominator=denominator)

    unequal_warning: str | None = None
    if group_a.sample_size != group_b.sample_size:
        unequal_warning = (
            f"Unequal sample sizes ({label_a}: n={group_a.sample_size}, "
            f"{label_b}: n={group_b.sample_size}); differences are purely descriptive."
        )

    summary = (
        f"In {denominator} unique postings, {label_a} appears in {group_a.sample_size} "
        f"({group_a.prevalence_pct}%) vs {label_b} in {group_b.sample_size} "
        f"({group_b.prevalence_pct}%)."
    )

    return MarketComparison(
        comparison_name=comparison_name,
        denominator=denominator,
        group_a=group_a,
        group_b=group_b,
        unequal_sample_warning=unequal_warning,
        descriptive_summary=summary,
        limitations=(
            "Descriptive comparison on a retrieved sample only; no statistical "
            "significance test is implied."
        ),
    )


def compare_skills(
    postings: Sequence[JobPosting],
    extractions: Sequence[JobSkillExtraction],
    *,
    skill_a: str,
    skill_b: str,
) -> MarketComparison:
    """Compare posting counts and disclosed salary medians for two normalized skills."""
    norm_a = normalize_skill_name(skill_a)
    norm_b = normalize_skill_name(skill_b)

    jobs_by_skill: dict[str, set[str]] = defaultdict(set)
    for ext in extractions:
        for sig in ext.skills:
            jobs_by_skill[normalize_skill_name(sig.name)].add(ext.job_id)

    posting_map = {p.id: p for p in postings}
    postings_a = [posting_map[jid] for jid in jobs_by_skill[norm_a] if jid in posting_map]
    postings_b = [posting_map[jid] for jid in jobs_by_skill[norm_b] if jid in posting_map]

    return _compare_subsets(
        comparison_name=f"{norm_a} vs {norm_b}",
        label_a=norm_a,
        postings_a=postings_a,
        label_b=norm_b,
        postings_b=postings_b,
        denominator=len(postings),
    )


def compare_cities(
    postings: Sequence[JobPosting],
    *,
    city_a: str,
    city_b: str,
) -> MarketComparison:
    """Compare posting counts and disclosed salary medians between two normalized cities."""
    norm_a = normalize_city_name(city_a)
    norm_b = normalize_city_name(city_b)

    postings_a = [p for p in postings if p.location and normalize_city_name(p.location) == norm_a]
    postings_b = [p for p in postings if p.location and normalize_city_name(p.location) == norm_b]

    return _compare_subsets(
        comparison_name=f"{norm_a} vs {norm_b}",
        label_a=norm_a,
        postings_a=postings_a,
        label_b=norm_b,
        postings_b=postings_b,
        denominator=len(postings),
    )
