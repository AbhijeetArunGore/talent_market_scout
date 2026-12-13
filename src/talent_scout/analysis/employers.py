"""Employer posting frequency and role-diversity analysis."""

from collections import Counter, defaultdict
from collections.abc import Sequence

from talent_scout.analysis.schemas import EmployerReport
from talent_scout.providers.jobs.schemas import JobPosting


def analyze_employers(postings: Sequence[JobPosting]) -> EmployerReport:
    """Aggregate unique employers, posting counts, and employers with multiple distinct roles."""
    total = len(postings)
    counts: Counter[str] = Counter()
    roles_by_employer: dict[str, set[str]] = defaultdict(set)
    missing_company = 0

    for posting in postings:
        if not posting.company:
            missing_company += 1
            continue
        counts[posting.company] += 1
        roles_by_employer[posting.company].add(posting.title)

    multi_role = {
        employer: sorted(titles)
        for employer, titles in sorted(roles_by_employer.items())
        if len(titles) > 1
    }

    return EmployerReport(
        denominator=total,
        unique_employer_count=len(counts),
        employer_posting_counts=dict(counts.most_common()),
        multi_role_employers=multi_role,
        missing_company_count=missing_company,
    )
