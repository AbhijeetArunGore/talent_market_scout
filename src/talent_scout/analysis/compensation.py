"""Compensation intelligence with strict currency, period, and prediction isolation."""

import math
from collections import defaultdict
from collections.abc import Sequence
from statistics import mean, median

from talent_scout.analysis.schemas import CompensationGroupStats, CompensationReport
from talent_scout.providers.jobs.schemas import JobPosting


def linear_quantile(sorted_values: Sequence[float], q: float) -> float:
    """Compute Type-7 linear interpolation quantile (equivalent to numpy method='linear')."""
    if not sorted_values:
        raise ValueError("Cannot compute quantile of empty sequence.")
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    pos = q * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return float(sorted_values[lo])
    fraction = pos - lo
    return float(sorted_values[lo] + fraction * (sorted_values[hi] - sorted_values[lo]))


def posting_salary_midpoint(posting: JobPosting) -> float | None:
    """Return posting-level representative salary from valid min/max bounds."""
    if posting.salary_min is not None and posting.salary_max is not None:
        return (posting.salary_min + posting.salary_max) / 2.0
    if posting.salary_min is not None:
        return posting.salary_min
    if posting.salary_max is not None:
        return posting.salary_max
    return None


def analyze_compensation(
    postings: Sequence[JobPosting],
    *,
    min_sample_for_quartiles: int = 4,
) -> CompensationReport:
    """Compute compensation statistics strictly grouped by (currency, period, is_predicted)."""
    total = len(postings)
    methodology_note = (
        "Posting-level representative salary uses (salary_min + salary_max) / 2 when both "
        "bounds exist, or the single available bound. Groups strictly isolate currency, "
        "salary_period, and salary_is_predicted. Quartiles use Type-7 linear interpolation "
        "when sample_size >= min_sample_for_quartiles; outliers use Tukey 1.5 * IQR fences."
    )

    if total == 0:
        return CompensationReport(
            total_postings=0,
            postings_with_valid_salary=0,
            observed_salary_count=0,
            observed_salary_pct=0.0,
            predicted_salary_count=0,
            predicted_salary_pct=0.0,
            missing_salary_count=0,
            missing_salary_pct=100.0,
            groups=[],
            insufficient_data_reason="No postings available for compensation analysis.",
            methodology_note=methodology_note,
        )

    buckets: dict[tuple[str, str, bool | None], list[tuple[str, float]]] = defaultdict(list)
    observed_count = 0
    predicted_count = 0
    valid_count = 0

    for posting in postings:
        midpoint = posting_salary_midpoint(posting)
        if midpoint is None or not posting.salary_currency:
            continue
        valid_count += 1
        if posting.salary_is_predicted is True:
            predicted_count += 1
        elif posting.salary_is_predicted is False:
            observed_count += 1

        key = (posting.salary_currency, posting.salary_period, posting.salary_is_predicted)
        buckets[key].append((posting.id, midpoint))

    groups: list[CompensationGroupStats] = []
    for (currency, period, is_predicted), entries in sorted(
        buckets.items(),
        key=lambda item: (item[0][0], item[0][1], str(item[0][2])),
    ):
        sorted_entries = sorted(entries, key=lambda pair: pair[1])
        values = [val for _, val in sorted_entries]
        n = len(values)
        sufficient = n >= min_sample_for_quartiles

        q1: float | None = None
        q3: float | None = None
        iqr: float | None = None
        outlier_ids: list[str] = []

        if sufficient:
            q1_raw = linear_quantile(values, 0.25)
            q3_raw = linear_quantile(values, 0.75)
            iqr_raw = q3_raw - q1_raw
            q1 = round(q1_raw, 2)
            q3 = round(q3_raw, 2)
            iqr = round(iqr_raw, 2)

            lower_fence = q1_raw - 1.5 * iqr_raw
            upper_fence = q3_raw + 1.5 * iqr_raw
            outlier_ids = sorted(
                jid for jid, val in entries if val < lower_fence or val > upper_fence
            )

        groups.append(
            CompensationGroupStats(
                currency=currency,
                period=period,
                is_predicted=is_predicted,
                sample_size=n,
                min_salary=round(min(values), 2),
                max_salary=round(max(values), 2),
                mean_salary=round(float(mean(values)), 2),
                median_salary=round(float(median(values)), 2),
                q1_salary=q1,
                q3_salary=q3,
                iqr_salary=iqr,
                outlier_count=len(outlier_ids),
                outlier_job_ids=outlier_ids,
                sufficient_for_distribution=sufficient,
                supporting_job_ids=sorted(jid for jid, _ in entries),
            )
        )

    missing_count = total - valid_count
    insufficient_reason: str | None = None
    if valid_count == 0:
        insufficient_reason = "No postings contained valid numeric salary and currency."
    elif not any(g.sufficient_for_distribution for g in groups):
        insufficient_reason = (
            f"All homogeneous salary groups have fewer than {min_sample_for_quartiles} "
            "observations; quartiles are withheld."
        )

    return CompensationReport(
        total_postings=total,
        postings_with_valid_salary=valid_count,
        observed_salary_count=observed_count,
        observed_salary_pct=round((observed_count / total) * 100.0, 2),
        predicted_salary_count=predicted_count,
        predicted_salary_pct=round((predicted_count / total) * 100.0, 2),
        missing_salary_count=missing_count,
        missing_salary_pct=round((missing_count / total) * 100.0, 2),
        groups=groups,
        insufficient_data_reason=insufficient_reason,
        methodology_note=methodology_note,
    )
