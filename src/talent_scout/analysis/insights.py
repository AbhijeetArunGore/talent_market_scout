"""Deterministic insight candidate generation with strict evidence traceability."""

from collections.abc import Sequence

from talent_scout.agent.schemas import SkillFrequency
from talent_scout.analysis.schemas import (
    CompensationReport,
    ConfidencePolicyReport,
    DeterministicInsight,
    ExperienceReport,
    GeographyReport,
    RecencyReport,
)
from talent_scout.providers.jobs.schemas import JobPosting


def _urls_for_ids(job_ids: Sequence[str], url_map: dict[str, str], *, limit: int = 10) -> list[str]:
    urls: list[str] = []
    for jid in job_ids:
        url = url_map.get(jid)
        if url and url not in urls:
            urls.append(url)
        if len(urls) >= limit:
            break
    return urls


def generate_deterministic_insights(
    *,
    postings: Sequence[JobPosting],
    skill_frequencies: Sequence[SkillFrequency],
    geography: GeographyReport,
    compensation: CompensationReport,
    recency: RecencyReport,
    experience: ExperienceReport,
    confidence: ConfidencePolicyReport,
) -> list[DeterministicInsight]:
    """Generate traceable insight candidates strictly from computed metrics."""
    n = len(postings)
    if n == 0:
        return []

    url_map = {p.id: str(p.source_url) for p in postings if p.source_url is not None}
    insights: list[DeterministicInsight] = []

    if skill_frequencies:
        top_skill = skill_frequencies[0]
        insights.append(
            DeterministicInsight(
                insight_id="insight-top-skill",
                category="skills",
                description=(
                    f"{top_skill.skill} appears in {top_skill.prevalence_pct}% "
                    f"({top_skill.job_count}/{n}) of retrieved unique postings."
                ),
                metric_name="top_skill_prevalence_pct",
                metric_value=f"{top_skill.prevalence_pct}%",
                denominator=n,
                supporting_job_ids=top_skill.supporting_job_ids,
                evidence_urls=_urls_for_ids(top_skill.supporting_job_ids, url_map),
                confidence_limitation=confidence.overall_label,
            )
        )

    if geography.city_counts:
        top_city, city_count = next(iter(geography.city_counts.items()))
        city_pct = round((city_count / n) * 100.0, 2)
        supporting = geography.supporting_job_ids_by_city.get(top_city, [])
        insights.append(
            DeterministicInsight(
                insight_id="insight-top-city",
                category="geography",
                description=(
                    f"{top_city} accounts for {city_pct}% ({city_count}/{n}) of retrieved postings."
                ),
                metric_name="top_city_share_pct",
                metric_value=f"{city_pct}%",
                denominator=n,
                supporting_job_ids=supporting,
                evidence_urls=_urls_for_ids(supporting, url_map),
                confidence_limitation=confidence.overall_label,
            )
        )

    valid_sal_ids = [jid for g in compensation.groups for jid in g.supporting_job_ids]
    usable_pct = round((compensation.postings_with_valid_salary / n) * 100.0, 2)
    insights.append(
        DeterministicInsight(
            insight_id="insight-salary-coverage",
            category="compensation",
            description=(
                f"{usable_pct}% ({compensation.postings_with_valid_salary}/{n}) of retrieved "
                f"postings contain usable salary values ({compensation.observed_salary_pct}% "
                f"observed, {compensation.predicted_salary_pct}% predicted)."
            ),
            metric_name="usable_salary_coverage_pct",
            metric_value=f"{usable_pct}%",
            denominator=n,
            supporting_job_ids=sorted(set(valid_sal_ids)),
            evidence_urls=_urls_for_ids(valid_sal_ids, url_map),
            confidence_limitation=(
                compensation.insufficient_data_reason or confidence.overall_label
            ),
        )
    )

    if recency.created_at_coverage_pct > 0:
        last_30_ids = [
            jid
            for b in recency.buckets
            if b.label in {"last_7_days", "8_to_30_days"}
            for jid in b.supporting_job_ids
        ]
        last_30_pct = round((recency.last_30_days_count / n) * 100.0, 2)
        insights.append(
            DeterministicInsight(
                insight_id="insight-recency-30d",
                category="recency",
                description=(
                    f"{last_30_pct}% ({recency.last_30_days_count}/{n}) of retrieved "
                    "postings were created within 30 days of the snapshot timestamp."
                ),
                metric_name="last_30_days_pct",
                metric_value=f"{last_30_pct}%",
                denominator=n,
                supporting_job_ids=sorted(set(last_30_ids)),
                evidence_urls=_urls_for_ids(last_30_ids, url_map),
                confidence_limitation="Single snapshot; does not establish hiring trends.",
            )
        )

    if experience.explicit_level_count > 0:
        classified_pct = round((experience.explicit_level_count / n) * 100.0, 2)
        insights.append(
            DeterministicInsight(
                insight_id="insight-experience-coverage",
                category="experience",
                description=(
                    f"Explicit numeric experience requirements were found in "
                    f"{classified_pct}% ({experience.explicit_level_count}/{n}) of postings."
                ),
                metric_name="explicit_experience_coverage_pct",
                metric_value=f"{classified_pct}%",
                denominator=n,
                supporting_job_ids=[p.id for p in postings],
                evidence_urls=_urls_for_ids([p.id for p in postings], url_map),
                confidence_limitation=(
                    f"{experience.unclassified_level_count} posting(s) lacked explicit years."
                ),
            )
        )

    return insights
