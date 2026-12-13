"""Typed Pydantic schemas for the Phase 5 Market Intelligence Engine."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from talent_scout.agent.schemas import SkillFrequency

ConfidenceLabel = Literal[
    "Insufficient evidence",
    "Limited evidence",
    "Moderate evidence",
    "Stronger descriptive evidence",
]


class DataQualityReport(BaseModel):
    """Formal data quality and completeness metrics for retrieved job postings."""

    total_retrieved_records: int = Field(ge=0)
    unique_records: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    duplicate_rate_pct: float = Field(ge=0.0, le=100.0)
    missing_title_count: int = Field(ge=0)
    missing_title_rate_pct: float = Field(ge=0.0, le=100.0)
    missing_company_count: int = Field(ge=0)
    missing_company_rate_pct: float = Field(ge=0.0, le=100.0)
    missing_location_count: int = Field(ge=0)
    missing_location_rate_pct: float = Field(ge=0.0, le=100.0)
    missing_description_count: int = Field(ge=0)
    missing_description_rate_pct: float = Field(ge=0.0, le=100.0)
    missing_salary_count: int = Field(ge=0)
    missing_salary_rate_pct: float = Field(ge=0.0, le=100.0)
    invalid_salary_count: int = Field(ge=0)
    invalid_salary_rate_pct: float = Field(ge=0.0, le=100.0)
    missing_created_at_count: int = Field(ge=0)
    missing_created_at_rate_pct: float = Field(ge=0.0, le=100.0)
    invalid_source_url_count: int = Field(ge=0)
    invalid_source_url_rate_pct: float = Field(ge=0.0, le=100.0)
    excluded_records_by_reason: dict[str, int] = Field(default_factory=dict)


class CompensationGroupStats(BaseModel):
    """Compensation statistics for one homogeneous (currency, period, is_predicted) group."""

    currency: str
    period: str
    is_predicted: bool | None
    sample_size: int = Field(ge=1)
    min_salary: float = Field(ge=0.0)
    max_salary: float = Field(ge=0.0)
    mean_salary: float = Field(ge=0.0)
    median_salary: float = Field(ge=0.0)
    q1_salary: float | None = None
    q3_salary: float | None = None
    iqr_salary: float | None = None
    outlier_count: int = Field(default=0, ge=0)
    outlier_job_ids: list[str] = Field(default_factory=list)
    sufficient_for_distribution: bool = False
    percentile_method: str = "linear_interpolation_r7"
    supporting_job_ids: list[str] = Field(default_factory=list)


class CompensationReport(BaseModel):
    """Complete compensation intelligence report with strict currency/period isolation."""

    total_postings: int = Field(ge=0)
    postings_with_valid_salary: int = Field(ge=0)
    observed_salary_count: int = Field(ge=0)
    observed_salary_pct: float = Field(ge=0.0, le=100.0)
    predicted_salary_count: int = Field(ge=0)
    predicted_salary_pct: float = Field(ge=0.0, le=100.0)
    missing_salary_count: int = Field(ge=0)
    missing_salary_pct: float = Field(ge=0.0, le=100.0)
    groups: list[CompensationGroupStats] = Field(default_factory=list)
    insufficient_data_reason: str | None = None
    methodology_note: str


class RecencyBucket(BaseModel):
    """Age bucket for posting creation timestamps relative to reference_timestamp."""

    label: str
    count: int = Field(ge=0)
    pct: float = Field(ge=0.0, le=100.0)
    supporting_job_ids: list[str] = Field(default_factory=list)


class RecencyReport(BaseModel):
    """Temporal and recency analysis strictly separated from historical trends."""

    reference_timestamp: datetime
    oldest_created_at: datetime | None = None
    newest_created_at: datetime | None = None
    created_at_coverage_pct: float = Field(ge=0.0, le=100.0)
    missing_created_at_count: int = Field(ge=0)
    last_7_days_count: int = Field(ge=0)
    last_30_days_count: int = Field(ge=0)
    last_90_days_count: int = Field(ge=0)
    buckets: list[RecencyBucket] = Field(default_factory=list)
    creation_date_distribution: dict[str, int] = Field(default_factory=dict)
    retrieval_date_distribution: dict[str, int] = Field(default_factory=dict)
    snapshot_limitation_note: str


class SkillPairStats(BaseModel):
    """Co-occurrence statistics for a pair of normalized skills."""

    skills: tuple[str, str]
    job_count: int = Field(ge=1)
    prevalence_pct: float = Field(ge=0.0, le=100.0)
    jaccard_similarity: float = Field(ge=0.0, le=1.0)
    supporting_job_ids: list[str] = Field(default_factory=list)


class SkillTripleStats(BaseModel):
    """Co-occurrence statistics for a triple of normalized skills."""

    skills: tuple[str, str, str]
    job_count: int = Field(ge=1)
    prevalence_pct: float = Field(ge=0.0, le=100.0)
    supporting_job_ids: list[str] = Field(default_factory=list)


class ExperienceReport(BaseModel):
    """Experience-level and employment-type distribution."""

    total_postings: int = Field(ge=0)
    level_counts: dict[str, int] = Field(default_factory=dict)
    explicit_level_count: int = Field(ge=0)
    inferred_level_count: int = Field(ge=0)
    unclassified_level_count: int = Field(ge=0)
    years_min_median: float | None = None
    years_max_median: float | None = None
    employment_type_counts: dict[str, int] = Field(default_factory=dict)
    unclassified_employment_count: int = Field(ge=0)
    methodology_note: str


class GeographyReport(BaseModel):
    """Geographic distribution across cities, regions, and countries."""

    denominator: int = Field(ge=0)
    city_counts: dict[str, int] = Field(default_factory=dict)
    region_counts: dict[str, int] = Field(default_factory=dict)
    country_counts: dict[str, int] = Field(default_factory=dict)
    normalized_city_variants: dict[str, list[str]] = Field(default_factory=dict)
    missing_location_count: int = Field(ge=0)
    supporting_job_ids_by_city: dict[str, list[str]] = Field(default_factory=dict)


class EmployerReport(BaseModel):
    """Employer posting activity and role diversity."""

    denominator: int = Field(ge=0)
    unique_employer_count: int = Field(ge=0)
    employer_posting_counts: dict[str, int] = Field(default_factory=dict)
    multi_role_employers: dict[str, list[str]] = Field(default_factory=dict)
    missing_company_count: int = Field(ge=0)


class ComparisonGroupMetrics(BaseModel):
    """Descriptive metrics for one side of a market comparison."""

    label: str
    sample_size: int = Field(ge=0)
    prevalence_pct: float = Field(ge=0.0, le=100.0)
    median_salary_by_currency: dict[str, float] = Field(default_factory=dict)
    supporting_job_ids: list[str] = Field(default_factory=list)


class MarketComparison(BaseModel):
    """Descriptive comparison between two market segments."""

    comparison_name: str
    denominator: int = Field(ge=0)
    group_a: ComparisonGroupMetrics
    group_b: ComparisonGroupMetrics
    unequal_sample_warning: str | None = None
    descriptive_summary: str
    limitations: str


class ConfidenceDimension(BaseModel):
    """Individual transparent confidence dimension."""

    name: str
    score: float = Field(ge=0.0, le=1.0)
    label: ConfidenceLabel
    detail: str


class ConfidencePolicyReport(BaseModel):
    """Multi-dimensional confidence assessment with explicit weights and thresholds."""

    dimensions: list[ConfidenceDimension] = Field(default_factory=list)
    overall_score: float = Field(ge=0.0, le=1.0)
    overall_label: ConfidenceLabel
    weights: dict[str, float] = Field(default_factory=dict)
    thresholds: dict[str, float] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)


class DeterministicInsight(BaseModel):
    """Evidence-backed insight candidate computed deterministically in Python."""

    insight_id: str
    category: str
    description: str
    metric_name: str
    metric_value: str
    denominator: int = Field(ge=0)
    supporting_job_ids: list[str] = Field(default_factory=list)
    evidence_urls: list[str] = Field(default_factory=list)
    confidence_limitation: str


class MarketIntelligenceReport(BaseModel):
    """Comprehensive Phase 5 deterministic market intelligence payload."""

    taxonomy_version: str
    data_quality: DataQualityReport
    compensation: CompensationReport
    recency: RecencyReport
    skill_frequencies: list[SkillFrequency] = Field(default_factory=list)
    skill_pairs: list[SkillPairStats] = Field(default_factory=list)
    skill_triples: list[SkillTripleStats] = Field(default_factory=list)
    experience: ExperienceReport
    geography: GeographyReport
    employers: EmployerReport
    comparisons: list[MarketComparison] = Field(default_factory=list)
    confidence: ConfidencePolicyReport
    insights: list[DeterministicInsight] = Field(default_factory=list)
    historical_data_status: str = (
        "Not retrieved: Adzuna historical endpoint (/jobs/{country}/history) "
        "is separate from search snapshots and was not queried."
    )
