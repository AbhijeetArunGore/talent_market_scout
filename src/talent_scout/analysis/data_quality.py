"""Formal data quality and completeness assessment for retrieved job postings."""

from collections.abc import Sequence

from talent_scout.analysis.schemas import DataQualityReport
from talent_scout.providers.jobs.schemas import JobPosting


def _pct(count: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((count / denominator) * 100.0, 2)


def assess_data_quality(
    postings: Sequence[JobPosting],
    *,
    total_retrieved_records: int | None = None,
    invalid_record_count: int = 0,
) -> DataQualityReport:
    """Compute formal data quality and completeness metrics without silent exclusions."""
    unique_count = len(postings)
    retrieved_total = (
        max(total_retrieved_records, unique_count)
        if total_retrieved_records is not None
        else unique_count
    )
    duplicate_count = max(0, retrieved_total - unique_count - invalid_record_count)

    missing_title = 0
    missing_company = 0
    missing_location = 0
    missing_description = 0
    missing_salary = 0
    invalid_salary = 0
    missing_created_at = 0
    invalid_source_url = 0

    for posting in postings:
        if not posting.title.strip():
            missing_title += 1
        if not posting.company:
            missing_company += 1
        if not posting.location:
            missing_location += 1
        if not posting.description:
            missing_description += 1

        has_bounds = posting.salary_min is not None or posting.salary_max is not None
        if not has_bounds:
            missing_salary += 1
        elif not posting.salary_currency:
            invalid_salary += 1

        if posting.created_at is None:
            missing_created_at += 1
        if posting.source_url is None:
            invalid_source_url += 1

    excluded: dict[str, int] = {}
    if invalid_record_count > 0:
        excluded["schema_validation_failed"] = invalid_record_count
    if duplicate_count > 0:
        excluded["duplicate_posting"] = duplicate_count
    if missing_salary > 0:
        excluded["missing_salary_for_compensation"] = missing_salary
    if invalid_salary > 0:
        excluded["missing_currency_for_compensation"] = invalid_salary

    return DataQualityReport(
        total_retrieved_records=retrieved_total,
        unique_records=unique_count,
        duplicate_count=duplicate_count,
        duplicate_rate_pct=_pct(duplicate_count, retrieved_total),
        missing_title_count=missing_title,
        missing_title_rate_pct=_pct(missing_title, unique_count),
        missing_company_count=missing_company,
        missing_company_rate_pct=_pct(missing_company, unique_count),
        missing_location_count=missing_location,
        missing_location_rate_pct=_pct(missing_location, unique_count),
        missing_description_count=missing_description,
        missing_description_rate_pct=_pct(missing_description, unique_count),
        missing_salary_count=missing_salary,
        missing_salary_rate_pct=_pct(missing_salary, unique_count),
        invalid_salary_count=invalid_salary,
        invalid_salary_rate_pct=_pct(invalid_salary, unique_count),
        missing_created_at_count=missing_created_at,
        missing_created_at_rate_pct=_pct(missing_created_at, unique_count),
        invalid_source_url_count=invalid_source_url,
        invalid_source_url_rate_pct=_pct(invalid_source_url, unique_count),
        excluded_records_by_reason=excluded,
    )
