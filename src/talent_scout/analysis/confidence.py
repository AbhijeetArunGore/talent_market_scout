"""Configurable multi-dimensional confidence policy."""

from collections.abc import Sequence
from dataclasses import dataclass

from talent_scout.agent.schemas import JobSkillExtraction
from talent_scout.analysis.schemas import (
    CompensationReport,
    ConfidenceDimension,
    ConfidenceLabel,
    ConfidencePolicyReport,
    DataQualityReport,
    RecencyReport,
)


@dataclass(frozen=True)
class ConfidenceThresholds:
    """Configurable thresholds for confidence scoring."""

    min_sample_adequate: int = 20
    min_sample_strong: int = 50
    min_compensation_sample: int = 4


_DEFAULT_WEIGHTS: dict[str, float] = {
    "sample_adequacy": 0.25,
    "data_completeness": 0.20,
    "source_coverage": 0.15,
    "extraction_coverage": 0.15,
    "temporal_coverage": 0.10,
    "compensation_reliability": 0.15,
}


def score_to_label(score: float) -> ConfidenceLabel:
    """Map normalized [0.0, 1.0] score to an interpretable descriptive label."""
    if score < 0.25:
        return "Insufficient evidence"
    if score < 0.50:
        return "Limited evidence"
    if score < 0.75:
        return "Moderate evidence"
    return "Stronger descriptive evidence"


def assess_confidence(
    *,
    data_quality: DataQualityReport,
    compensation: CompensationReport,
    recency: RecencyReport,
    extractions: Sequence[JobSkillExtraction],
    thresholds: ConfidenceThresholds | None = None,
) -> ConfidencePolicyReport:
    """Evaluate six transparent confidence dimensions from deterministic metrics."""
    cfg = thresholds or ConfidenceThresholds()
    n = data_quality.unique_records

    if n == 0:
        dims = [
            ConfidenceDimension(
                name=name,
                score=0.0,
                label="Insufficient evidence",
                detail="No unique postings available.",
            )
            for name in _DEFAULT_WEIGHTS
        ]
        return ConfidencePolicyReport(
            dimensions=dims,
            overall_score=0.0,
            overall_label="Insufficient evidence",
            weights=dict(_DEFAULT_WEIGHTS),
            thresholds={
                "min_sample_adequate": float(cfg.min_sample_adequate),
                "min_sample_strong": float(cfg.min_sample_strong),
                "min_compensation_sample": float(cfg.min_compensation_sample),
            },
            limitations=["Dataset contains 0 unique postings."],
        )

    sample_score = round(min(1.0, n / cfg.min_sample_strong), 4)
    avg_missing = (
        data_quality.missing_company_rate_pct
        + data_quality.missing_location_rate_pct
        + data_quality.missing_description_rate_pct
    ) / 3.0
    completeness_score = round(max(0.0, 1.0 - (avg_missing / 100.0)), 4)
    source_score = round(max(0.0, 1.0 - (data_quality.invalid_source_url_rate_pct / 100.0)), 4)
    extraction_score = round(min(1.0, len(extractions) / n), 4)
    temporal_score = round(recency.created_at_coverage_pct / 100.0, 4)
    comp_raw = (compensation.observed_salary_pct + 0.3 * compensation.predicted_salary_pct) / 100.0
    comp_score = round(min(1.0, max(0.0, comp_raw)), 4)

    raw_scores = {
        "sample_adequacy": (
            sample_score,
            f"{n} unique postings (strong target: {cfg.min_sample_strong}).",
        ),
        "data_completeness": (
            completeness_score,
            f"Average missing rate across company/location/description: {avg_missing:.1f}%.",
        ),
        "source_coverage": (
            source_score,
            f"Valid source URL rate: {100.0 - data_quality.invalid_source_url_rate_pct:.1f}%.",
        ),
        "extraction_coverage": (
            extraction_score,
            f"Skill extraction covered {len(extractions)} of {n} unique postings.",
        ),
        "temporal_coverage": (
            temporal_score,
            f"Creation timestamp coverage: {recency.created_at_coverage_pct:.1f}%.",
        ),
        "compensation_reliability": (
            comp_score,
            f"Observed salary: {compensation.observed_salary_pct:.1f}%, "
            f"predicted: {compensation.predicted_salary_pct:.1f}%.",
        ),
    }

    dimensions = [
        ConfidenceDimension(
            name=name,
            score=score,
            label=score_to_label(score),
            detail=detail,
        )
        for name, (score, detail) in raw_scores.items()
    ]

    overall_score = round(
        sum(raw_scores[name][0] * weight for name, weight in _DEFAULT_WEIGHTS.items()),
        4,
    )
    overall_label = score_to_label(overall_score)

    limitations: list[str] = [
        "Confidence reflects retrieved sample quality, not statistical "
        "representativeness of the full labor market."
    ]
    if n < cfg.min_sample_adequate:
        limitations.append(
            f"Sample size ({n}) is below the adequate threshold ({cfg.min_sample_adequate})."
        )
    if compensation.postings_with_valid_salary < cfg.min_compensation_sample:
        limitations.append(
            f"Valid salary observations ({compensation.postings_with_valid_salary}) are "
            f"below the quartile threshold ({cfg.min_compensation_sample})."
        )
    if data_quality.missing_description_rate_pct > 25.0:
        limitations.append(
            f"Missing descriptions ({data_quality.missing_description_rate_pct}%) "
            "limit skill extraction recall."
        )

    return ConfidencePolicyReport(
        dimensions=dimensions,
        overall_score=overall_score,
        overall_label=overall_label,
        weights=dict(_DEFAULT_WEIGHTS),
        thresholds={
            "min_sample_adequate": float(cfg.min_sample_adequate),
            "min_sample_strong": float(cfg.min_sample_strong),
            "min_compensation_sample": float(cfg.min_compensation_sample),
        },
        limitations=limitations,
    )
