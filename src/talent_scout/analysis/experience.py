"""Experience-level and employment-type analysis without title-only assumptions."""

from collections import Counter
from collections.abc import Sequence
from statistics import median

from talent_scout.agent.schemas import JobSkillExtraction
from talent_scout.analysis.schemas import ExperienceReport
from talent_scout.providers.jobs.schemas import JobPosting


def _classify_years(years_min: int | None, years_max: int | None) -> str | None:
    """Map explicit numeric experience years to a conservative level."""
    ref = years_min if years_min is not None else years_max
    if ref is None:
        return None
    if ref == 0:
        return "entry"
    if ref <= 2:
        return "junior"
    if ref <= 5:
        return "mid"
    return "senior"


def _classify_employment_type(raw_type: str | None) -> str:
    """Normalize employment_type into canonical buckets without forcing unknowns."""
    if not raw_type:
        return "unclassified"
    lowered = raw_type.lower()
    if "intern" in lowered:
        return "internship"
    if "contract" in lowered:
        return "contract"
    if "part_time" in lowered or "part-time" in lowered or "part time" in lowered:
        return "part_time"
    if "full_time" in lowered or "full-time" in lowered or "full time" in lowered:
        return "full_time"
    if "permanent" in lowered:
        return "permanent"
    return "unclassified"


def analyze_experience_and_employment(
    postings: Sequence[JobPosting],
    extractions: Sequence[JobSkillExtraction],
) -> ExperienceReport:
    """Analyze experience levels and employment types while preserving unclassified records."""
    total = len(postings)
    extraction_by_id = {ext.job_id: ext for ext in extractions}

    level_counts: Counter[str] = Counter()
    employment_counts: Counter[str] = Counter()
    explicit_count = 0
    inferred_count = 0
    years_min_vals: list[int] = []
    years_max_vals: list[int] = []

    for posting in postings:
        emp_bucket = _classify_employment_type(posting.employment_type)
        employment_counts[emp_bucket] += 1

        ext = extraction_by_id.get(posting.id)
        if ext is not None and (
            ext.experience_years_min is not None or ext.experience_years_max is not None
        ):
            if ext.experience_years_min is not None:
                years_min_vals.append(ext.experience_years_min)
            if ext.experience_years_max is not None:
                years_max_vals.append(ext.experience_years_max)
            level = _classify_years(ext.experience_years_min, ext.experience_years_max)
            if level:
                level_counts[level] += 1
                explicit_count += 1
            else:
                level_counts["unclassified"] += 1
        else:
            # Do not infer experience level solely from job title
            level_counts["unclassified"] += 1

    unclassified_level = level_counts.get("unclassified", 0)
    unclassified_emp = employment_counts.get("unclassified", 0)

    return ExperienceReport(
        total_postings=total,
        level_counts=dict(level_counts),
        explicit_level_count=explicit_count,
        inferred_level_count=inferred_count,
        unclassified_level_count=unclassified_level,
        years_min_median=round(float(median(years_min_vals)), 2) if years_min_vals else None,
        years_max_median=round(float(median(years_max_vals)), 2) if years_max_vals else None,
        employment_type_counts=dict(employment_counts),
        unclassified_employment_count=unclassified_emp,
        methodology_note=(
            "Experience levels are classified strictly from explicit numeric experience "
            "requirements (0y=entry, 1-2y=junior, 3-5y=mid, 6+y=senior). Postings without "
            "explicit years remain 'unclassified' rather than being inferred from job titles."
        ),
    )
