"""End-to-end deterministic market intelligence pipeline."""

from collections.abc import Sequence
from datetime import datetime

from talent_scout.agent.schemas import JobSkillExtraction
from talent_scout.analysis.comparisons import compare_cities, compare_skills
from talent_scout.analysis.compensation import analyze_compensation
from talent_scout.analysis.confidence import ConfidenceThresholds, assess_confidence
from talent_scout.analysis.data_quality import assess_data_quality
from talent_scout.analysis.employers import analyze_employers
from talent_scout.analysis.experience import analyze_experience_and_employment
from talent_scout.analysis.geography import analyze_geography
from talent_scout.analysis.insights import generate_deterministic_insights
from talent_scout.analysis.recency import analyze_recency
from talent_scout.analysis.schemas import MarketComparison, MarketIntelligenceReport
from talent_scout.analysis.skills import (
    TAXONOMY_VERSION,
    aggregate_skill_metrics,
    analyze_skill_cooccurrence,
)
from talent_scout.providers.jobs.schemas import JobPosting


def run_intelligence_pipeline(
    postings: Sequence[JobPosting],
    extractions: Sequence[JobSkillExtraction],
    *,
    total_retrieved_postings: int | None = None,
    invalid_record_count: int = 0,
    reference_time: datetime | None = None,
    confidence_thresholds: ConfidenceThresholds | None = None,
) -> MarketIntelligenceReport:
    """Execute the full deterministic analytics pipeline on validated postings."""
    cfg = confidence_thresholds or ConfidenceThresholds()
    unique_count = len(postings)

    data_quality = assess_data_quality(
        postings,
        total_retrieved_records=total_retrieved_postings,
        invalid_record_count=invalid_record_count,
    )
    compensation = analyze_compensation(
        postings,
        min_sample_for_quartiles=cfg.min_compensation_sample,
    )
    recency = analyze_recency(postings, reference_time=reference_time)
    skill_frequencies, _ = aggregate_skill_metrics(extractions, total_unique_postings=unique_count)
    skill_pairs, skill_triples = analyze_skill_cooccurrence(
        extractions, total_unique_postings=unique_count
    )
    experience = analyze_experience_and_employment(postings, extractions)
    geography = analyze_geography(postings)
    employers = analyze_employers(postings)

    comparisons: list[MarketComparison] = []
    if len(skill_frequencies) >= 2:
        comparisons.append(
            compare_skills(
                postings,
                extractions,
                skill_a=skill_frequencies[0].skill,
                skill_b=skill_frequencies[1].skill,
            )
        )
    if len(geography.city_counts) >= 2:
        cities = list(geography.city_counts.keys())
        comparisons.append(compare_cities(postings, city_a=cities[0], city_b=cities[1]))

    confidence = assess_confidence(
        data_quality=data_quality,
        compensation=compensation,
        recency=recency,
        extractions=extractions,
        thresholds=cfg,
    )
    insights = generate_deterministic_insights(
        postings=postings,
        skill_frequencies=skill_frequencies,
        geography=geography,
        compensation=compensation,
        recency=recency,
        experience=experience,
        confidence=confidence,
    )

    return MarketIntelligenceReport(
        taxonomy_version=TAXONOMY_VERSION,
        data_quality=data_quality,
        compensation=compensation,
        recency=recency,
        skill_frequencies=skill_frequencies,
        skill_pairs=skill_pairs,
        skill_triples=skill_triples,
        experience=experience,
        geography=geography,
        employers=employers,
        comparisons=comparisons,
        confidence=confidence,
        insights=insights,
    )
