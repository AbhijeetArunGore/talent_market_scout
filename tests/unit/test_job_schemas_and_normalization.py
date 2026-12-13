"""Unit tests for canonical job schemas, normalization, and deduplication."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from talent_scout.providers.jobs.normalization import (
    deduplicate_postings,
    normalize_adzuna_record,
)
from talent_scout.providers.jobs.schemas import JobPosting, JobSearchQuery


def test_job_search_query_validation_and_normalization() -> None:
    """Validate and normalize JobSearchQuery fields."""
    query = JobSearchQuery(
        job_title="  Senior   Python Developer ",
        location="  Bangalore ",
        country="IN",
        keywords=[" FastAPI ", "  ", "PostgreSQL"],
        results_per_page=25,
    )

    assert query.job_title == "Senior Python Developer"
    assert query.location == "Bangalore"
    assert query.country == "in"
    assert query.keywords == ["FastAPI", "PostgreSQL"]


def test_job_search_query_rejects_inverted_salary() -> None:
    """Reject queries where salary_max < salary_min."""
    with pytest.raises(ValidationError):
        JobSearchQuery(job_title="Python Developer", salary_min=200000, salary_max=100000)


def test_normalize_adzuna_record_handles_html_salary_and_timestamps() -> None:
    """Normalize rich Adzuna record with HTML, disclosed salary, and UTC timestamp."""
    retrieved_at = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
    raw = {
        "id": "998877",
        "title": "<b>Senior Python Developer</b>",
        "description": "<p>FastAPI &amp; SQL</p>",
        "created": "2026-12-10T09:30:00Z",
        "redirect_url": "https://www.adzuna.in/jobs/details/998877",
        "salary_min": 1800000,
        "salary_max": 2400000,
        "salary_is_predicted": "0",
        "company": {"display_name": "Acme Corp"},
        "location": {"display_name": "Bangalore, Karnataka", "area": ["India", "Bangalore"]},
        "category": {"tag": "it-jobs", "label": "IT Jobs"},
        "contract_time": "full_time",
        "contract_type": "permanent",
    }

    posting = normalize_adzuna_record(raw, country="in", retrieved_at=retrieved_at)

    assert posting.id == "adzuna:998877"
    assert posting.source == "adzuna"
    assert posting.source_job_id == "998877"
    assert posting.title == "Senior Python Developer"
    assert posting.description == "FastAPI & SQL"
    assert posting.company == "Acme Corp"
    assert posting.location == "Bangalore, Karnataka"
    assert posting.salary_currency == "INR"
    assert posting.salary_period == "unknown"
    assert posting.salary_is_predicted is False
    assert posting.employment_type == "full_time / permanent"
    assert posting.created_at == datetime(2026, 12, 10, 9, 30, tzinfo=UTC)


def test_normalize_adzuna_record_handles_missing_fields_and_invalid_url() -> None:
    """Gracefully handle missing company/description, swapped salary, and invalid URL."""
    retrieved_at = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
    raw = {
        "title": "Python Engineer",
        "redirect_url": "invalid-url",
        "salary_min": 1500000,
        "salary_max": 1200000,
        "salary_is_predicted": "1",
    }

    posting = normalize_adzuna_record(raw, country="in", retrieved_at=retrieved_at)

    assert posting.id.startswith("adzuna:hash:")
    assert posting.source_job_id is None
    assert posting.company is None
    assert posting.description is None
    assert posting.source_url is None
    assert posting.salary_min == 1200000.0
    assert posting.salary_max == 1500000.0
    assert posting.salary_is_predicted is True


def test_normalize_adzuna_record_requires_title() -> None:
    """Records without a valid title raise ValueError."""
    with pytest.raises(ValueError, match="missing a valid job title"):
        normalize_adzuna_record(
            {"id": "123", "title": "   "},
            country="in",
            retrieved_at=datetime.now(UTC),
        )


def test_deduplicate_postings_preserves_distinct_and_removes_duplicates() -> None:
    """Deduplicate by (source, source_job_id) and fallback hash without dropping distinct jobs."""
    now = datetime.now(UTC)
    p1 = JobPosting(
        id="adzuna:1",
        source="adzuna",
        source_job_id="1",
        title="Python Developer",
        company="Acme",
        location="Bangalore",
        country="in",
        retrieved_at=now,
    )
    p1_dup = p1.model_copy(update={"title": "Python Developer (Repost)"})
    p2_distinct = JobPosting(
        id="adzuna:2",
        source="adzuna",
        source_job_id="2",
        title="Python Developer",
        company="Beta",
        location="Bangalore",
        country="in",
        retrieved_at=now,
    )
    p3_no_id_a = normalize_adzuna_record(
        {"title": "Backend Engineer", "company": {"display_name": "Gamma"}},
        country="in",
        retrieved_at=now,
    )
    p3_no_id_dup = normalize_adzuna_record(
        {"title": "Backend Engineer", "company": {"display_name": "Gamma"}},
        country="in",
        retrieved_at=now,
    )

    unique = deduplicate_postings([p1, p1_dup, p2_distinct, p3_no_id_a, p3_no_id_dup])

    assert [p.id for p in unique] == [p1.id, p2_distinct.id, p3_no_id_a.id]
