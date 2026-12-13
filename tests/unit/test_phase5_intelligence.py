"""Unit tests for Phase 5 analytics modules."""

from datetime import UTC, datetime, timedelta

from talent_scout.agent.schemas import JobSkillExtraction, SkillSignal
from talent_scout.analysis.comparisons import compare_cities, compare_skills
from talent_scout.analysis.compensation import analyze_compensation, linear_quantile
from talent_scout.analysis.confidence import ConfidenceThresholds, assess_confidence
from talent_scout.analysis.data_quality import assess_data_quality
from talent_scout.analysis.employers import analyze_employers
from talent_scout.analysis.experience import analyze_experience_and_employment
from talent_scout.analysis.geography import analyze_geography
from talent_scout.analysis.insights import generate_deterministic_insights
from talent_scout.analysis.recency import analyze_recency
from talent_scout.analysis.skills import (
    aggregate_skill_metrics,
    analyze_skill_cooccurrence,
    normalize_skill_name,
)
from talent_scout.providers.jobs.schemas import JobPosting


def _posting(
    pid: str,
    *,
    title: str = "AI Engineer",
    company: str | None = "Acme",
    location: str | None = "Bangalore, Karnataka",
    country: str = "in",
    description: str | None = "Python and FastAPI",
    salary_min: float | None = None,
    salary_max: float | None = None,
    salary_currency: str | None = None,
    salary_period: str = "unknown",
    salary_is_predicted: bool | None = None,
    created_at: datetime | None = None,
    retrieved_at: datetime | None = None,
    employment_type: str | None = "full_time / permanent",
    source_url: str | None = "https://www.adzuna.in/jobs/details/1",
) -> JobPosting:
    return JobPosting(
        id=pid,
        source="mock",
        source_job_id=pid,
        title=title,
        company=company,
        location=location,
        country=country,
        description=description,
        salary_min=salary_min,
        salary_max=salary_max,
        salary_currency=salary_currency,
        salary_period=salary_period,  # type: ignore[arg-type]
        salary_is_predicted=salary_is_predicted,
        created_at=created_at,
        retrieved_at=retrieved_at or datetime(2026, 12, 13, 12, 0, tzinfo=UTC),
        employment_type=employment_type,
        source_url=source_url,  # type: ignore[arg-type]
    )


def test_data_quality_assessment_separates_missing_and_invalid() -> None:
    """Assess missing fields, invalid currency, duplicates, and exclusion counts."""
    postings = [
        _posting(
            "m:1",
            salary_min=1000000,
            salary_max=1200000,
            salary_currency="INR",
            created_at=datetime(2026, 12, 10, tzinfo=UTC),
        ),
        _posting(
            "m:2",
            company=None,
            location=None,
            description=None,
            salary_min=500000,
            salary_currency=None,  # Invalid salary (no currency)
            source_url=None,
            created_at=None,
        ),
    ]

    report = assess_data_quality(postings, total_retrieved_records=4, invalid_record_count=1)

    assert report.total_retrieved_records == 4
    assert report.unique_records == 2
    assert report.duplicate_count == 1
    assert report.duplicate_rate_pct == 25.0
    assert report.missing_company_count == 1
    assert report.missing_location_count == 1
    assert report.missing_description_count == 1
    assert report.invalid_salary_count == 1
    assert report.invalid_source_url_count == 1
    assert report.missing_created_at_count == 1
    assert report.excluded_records_by_reason["schema_validation_failed"] == 1


def test_compensation_quartiles_outliers_and_strict_isolation() -> None:
    """Compute Q1/Q3/IQR/outliers with Type-7 quantile and separate currency/period/predicted."""
    assert linear_quantile([10.0, 20.0, 30.0, 40.0], 0.25) == 17.5
    assert linear_quantile([10.0, 20.0, 30.0, 40.0], 0.75) == 32.5

    postings = [
        _posting(
            "m:1",
            salary_min=1000,
            salary_max=1000,
            salary_currency="INR",
            salary_period="annual",
            salary_is_predicted=False,
        ),
        _posting(
            "m:2",
            salary_min=1200,
            salary_max=1200,
            salary_currency="INR",
            salary_period="annual",
            salary_is_predicted=False,
        ),
        _posting(
            "m:3",
            salary_min=1400,
            salary_max=1400,
            salary_currency="INR",
            salary_period="annual",
            salary_is_predicted=False,
        ),
        _posting(
            "m:4",
            salary_min=1600,
            salary_max=1600,
            salary_currency="INR",
            salary_period="annual",
            salary_is_predicted=False,
        ),
        _posting(
            "m:5",
            salary_min=5000,
            salary_max=5000,
            salary_currency="INR",
            salary_period="annual",
            salary_is_predicted=False,
        ),  # Outlier
        _posting(
            "m:6",
            salary_min=2000,
            salary_max=2000,
            salary_currency="INR",
            salary_period="annual",
            salary_is_predicted=True,
        ),  # Predicted (separate)
        _posting(
            "m:7",
            salary_min=150,
            salary_max=150,
            salary_currency="USD",
            salary_period="annual",
            salary_is_predicted=False,
        ),  # USD (separate)
        _posting("m:8"),  # Missing salary
    ]

    report = analyze_compensation(postings, min_sample_for_quartiles=4)

    assert report.total_postings == 8
    assert report.postings_with_valid_salary == 7
    assert report.observed_salary_count == 6
    assert report.predicted_salary_count == 1
    assert report.missing_salary_count == 1
    assert len(report.groups) == 3

    inr_obs = next(g for g in report.groups if g.currency == "INR" and g.is_predicted is False)
    assert inr_obs.sample_size == 5
    assert inr_obs.sufficient_for_distribution is True
    assert inr_obs.median_salary == 1400.0
    assert inr_obs.q1_salary == 1200.0
    assert inr_obs.q3_salary == 1600.0
    assert inr_obs.iqr_salary == 400.0
    assert inr_obs.outlier_count == 1
    assert inr_obs.outlier_job_ids == ["m:5"]


def test_recency_buckets_with_deterministic_reference_time() -> None:
    """Bucket posting ages deterministically using UTC reference_time."""
    ref = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
    postings = [
        _posting("m:1", created_at=ref - timedelta(days=2)),
        _posting("m:2", created_at=ref - timedelta(days=15)),
        _posting("m:3", created_at=ref - timedelta(days=45)),
        _posting("m:4", created_at=ref - timedelta(days=120)),
        _posting("m:5", created_at=None),
    ]

    report = analyze_recency(postings, reference_time=ref)

    assert report.last_7_days_count == 1
    assert report.last_30_days_count == 2
    assert report.last_90_days_count == 3
    assert report.missing_created_at_count == 1
    assert report.created_at_coverage_pct == 80.0


def test_skills_cooccurrence_and_jaccard() -> None:
    """Verify skill alias normalization, pairs, triples, and Jaccard similarity."""
    assert normalize_skill_name("JS") == "JavaScript"
    assert normalize_skill_name("Amazon Web Services") == "AWS"
    assert normalize_skill_name("LLMs") == "LLM"

    extractions = [
        JobSkillExtraction(
            job_id="m:1",
            skills=[
                SkillSignal(
                    name="Python", category="programming_language", requirement_level="required"
                ),
                SkillSignal(name="FastAPI", category="framework", requirement_level="required"),
                SkillSignal(name="PostgreSQL", category="database", requirement_level="preferred"),
            ],
        ),
        JobSkillExtraction(
            job_id="m:2",
            skills=[
                SkillSignal(
                    name="python3", category="programming_language", requirement_level="required"
                ),
                SkillSignal(name="Fast API", category="framework", requirement_level="mentioned"),
                SkillSignal(name="postgres", category="database", requirement_level="required"),
            ],
        ),
    ]

    pairs, triples = analyze_skill_cooccurrence(extractions, total_unique_postings=2)
    assert len(pairs) == 3
    assert pairs[0].job_count == 2
    assert pairs[0].jaccard_similarity == 1.0
    assert len(triples) == 1
    assert triples[0].skills == ("FastAPI", "PostgreSQL", "Python")


def test_experience_geography_employers_and_comparisons() -> None:
    """Verify experience classification, geo normalization, and comparisons."""
    postings = [
        _posting(
            "m:1",
            title="Senior AI Engineer",
            company="Acme",
            location="Bengaluru, Karnataka",
            employment_type="full_time / permanent",
            salary_min=2000,
            salary_max=2000,
            salary_currency="INR",
            salary_is_predicted=False,
        ),
        _posting(
            "m:2",
            title="ML Engineer",
            company="Acme",
            location="Bangalore, Karnataka",
            employment_type="contract",
        ),
        _posting(
            "m:3",
            title="Java Developer",
            company="Beta",
            location="Pune, Maharashtra",
            employment_type="internship",
        ),
    ]
    extractions = [
        JobSkillExtraction(
            job_id="m:1",
            skills=[SkillSignal(name="Python", category="programming_language")],
            experience_years_min=6,
        ),
        JobSkillExtraction(
            job_id="m:2",
            skills=[SkillSignal(name="Python", category="programming_language")],
            # No explicit years: must remain unclassified even though title says ML Engineer
        ),
        JobSkillExtraction(
            job_id="m:3",
            skills=[SkillSignal(name="Java", category="programming_language")],
            experience_years_min=2,
        ),
    ]

    exp = analyze_experience_and_employment(postings, extractions)
    assert exp.explicit_level_count == 2
    assert exp.unclassified_level_count == 1
    assert exp.level_counts["senior"] == 1
    assert exp.level_counts["junior"] == 1
    assert exp.employment_type_counts["full_time"] == 1
    assert exp.employment_type_counts["contract"] == 1
    assert exp.employment_type_counts["internship"] == 1

    geo = analyze_geography(postings)
    assert geo.city_counts == {"Bangalore": 2, "Pune": 1}
    assert geo.normalized_city_variants["Bangalore"] == [
        "Bangalore, Karnataka",
        "Bengaluru, Karnataka",
    ]

    emp = analyze_employers(postings)
    assert emp.unique_employer_count == 2
    assert "Acme" in emp.multi_role_employers

    comp = compare_skills(postings, extractions, skill_a="Python", skill_b="Java")
    assert comp.group_a.sample_size == 2
    assert comp.group_b.sample_size == 1
    assert comp.unequal_sample_warning is not None

    city_comp = compare_cities(postings, city_a="Bangalore", city_b="Pune")
    assert city_comp.group_a.sample_size == 2
    assert city_comp.group_b.sample_size == 1


def test_confidence_policy_and_deterministic_insights() -> None:
    """Verify multi-dimensional confidence scoring and traceable insights."""
    ref = datetime(2026, 12, 13, 12, 0, tzinfo=UTC)
    postings = [
        _posting(
            f"m:{i}",
            created_at=ref - timedelta(days=3),
            salary_min=1500000,
            salary_max=2000000,
            salary_currency="INR",
            salary_is_predicted=False,
        )
        for i in range(1, 6)
    ]
    extractions = [
        JobSkillExtraction(
            job_id=f"m:{i}",
            skills=[SkillSignal(name="Python", category="programming_language")],
        )
        for i in range(1, 6)
    ]

    dq = assess_data_quality(postings)
    comp = analyze_compensation(postings)
    rec = analyze_recency(postings, reference_time=ref)
    geo = analyze_geography(postings)
    exp = analyze_experience_and_employment(postings, extractions)
    freqs, _ = aggregate_skill_metrics(extractions, total_unique_postings=len(postings))

    conf = assess_confidence(
        data_quality=dq,
        compensation=comp,
        recency=rec,
        extractions=extractions,
        thresholds=ConfidenceThresholds(min_sample_adequate=10, min_sample_strong=20),
    )
    assert len(conf.dimensions) == 6
    assert 0.0 <= conf.overall_score <= 1.0

    insights = generate_deterministic_insights(
        postings=postings,
        skill_frequencies=freqs,
        geography=geo,
        compensation=comp,
        recency=rec,
        experience=exp,
        confidence=conf,
    )
    assert len(insights) >= 3
    for ins in insights:
        assert ins.denominator == 5
        assert len(ins.supporting_job_ids) > 0
