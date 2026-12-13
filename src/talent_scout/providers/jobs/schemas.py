"""Canonical job search, posting, and provenance schemas."""

from datetime import datetime
from typing import Any, Literal

from pydantic import (
    BaseModel,
    Field,
    HttpUrl,
    field_serializer,
    field_validator,
    model_validator,
)


def _normalize_optional_text(value: str | None) -> str | None:
    """Collapse internal whitespace and strip leading/trailing spaces."""
    if value is None:
        return None
    collapsed = " ".join(value.split())
    return collapsed or None


class JobSearchQuery(BaseModel):
    """Normalized search parameters for job providers."""

    job_title: str = Field(min_length=1, max_length=200)
    location: str | None = Field(default=None, max_length=200)
    country: str = Field(default="in", min_length=2, max_length=2)
    keywords: list[str] = Field(default_factory=list)
    page: int = Field(default=1, ge=1)
    results_per_page: int = Field(default=50, ge=1, le=50)
    salary_min: float | None = Field(default=None, ge=0.0)
    salary_max: float | None = Field(default=None, ge=0.0)
    sort_by: Literal["relevance", "date", "salary"] | None = None
    full_time: bool | None = None
    permanent: bool | None = None

    @field_validator("job_title")
    @classmethod
    def clean_job_title(cls, value: str) -> str:
        """Strip and collapse whitespace in job_title."""
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("job_title must not be blank.")
        return cleaned

    @field_validator("location")
    @classmethod
    def clean_location(cls, value: str | None) -> str | None:
        """Strip and collapse whitespace in location."""
        return _normalize_optional_text(value)

    @field_validator("country")
    @classmethod
    def clean_country(cls, value: str) -> str:
        """Normalize country code to lowercase ISO alpha-2."""
        normalized = value.strip().lower()
        if not normalized.isalpha() or len(normalized) != 2:
            raise ValueError("country must be a 2-letter alphabetic ISO code.")
        return normalized

    @field_validator("keywords")
    @classmethod
    def clean_keywords(cls, value: list[str]) -> list[str]:
        """Strip whitespace and drop empty keywords."""
        cleaned: list[str] = []
        for item in value:
            norm = " ".join(item.split())
            if norm:
                cleaned.append(norm)
        return cleaned

    @model_validator(mode="after")
    def validate_salary_bounds(self) -> "JobSearchQuery":
        """Ensure salary_max is not below salary_min when both are given."""
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_max < self.salary_min
        ):
            raise ValueError("salary_max must be greater than or equal to salary_min.")
        return self


class JobPosting(BaseModel):
    """Canonical representation of a retrieved job advertisement."""

    id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    source_job_id: str | None = None
    title: str = Field(min_length=1)
    company: str | None = None
    location: str | None = None
    country: str = Field(min_length=2, max_length=2)
    description: str | None = None
    salary_min: float | None = Field(default=None, ge=0.0)
    salary_max: float | None = Field(default=None, ge=0.0)
    salary_currency: str | None = None
    salary_period: Literal["annual", "monthly", "hourly", "unknown"] = "unknown"
    salary_is_predicted: bool | None = None
    source_url: HttpUrl | None = None
    created_at: datetime | None = None
    retrieved_at: datetime
    employment_type: str | None = None
    category: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        """Normalize whitespace in title."""
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("title must not be blank.")
        return cleaned

    @field_validator(
        "company",
        "location",
        "description",
        "employment_type",
        "category",
    )
    @classmethod
    def clean_optional_strings(cls, value: str | None) -> str | None:
        """Normalize whitespace in optional string fields."""
        return _normalize_optional_text(value)

    @field_validator("country")
    @classmethod
    def clean_country(cls, value: str) -> str:
        """Normalize country code to lowercase ISO alpha-2."""
        return value.strip().lower()

    @field_serializer("source_url")
    def serialize_source_url(self, value: HttpUrl | None) -> str | None:
        """Serialize HttpUrl as plain str for msgpack/JSON checkpointer compatibility."""
        return str(value) if value is not None else None

    @model_validator(mode="after")
    def validate_salary_range(self) -> "JobPosting":
        """Ensure salary_max >= salary_min when both are present."""
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_max < self.salary_min
        ):
            raise ValueError("salary_max cannot be less than salary_min.")
        return self


class RawJobPage(BaseModel):
    """Raw page response returned by a job provider before normalization."""

    provider: str
    page: int = Field(ge=1)
    country: str
    provider_reported_count: int | None = None
    records: list[dict[str, Any]] = Field(default_factory=list)
    retrieved_at: datetime


class SearchProvenance(BaseModel):
    """Traceable provenance and count accounting for a job search run."""

    provider: str
    country: str
    query: dict[str, Any]
    pages_requested: int = Field(ge=1)
    pages_fetched: int = Field(ge=0)
    retrieved_at: datetime
    status: Literal["success", "partial", "empty", "error"]
    provider_reported_count: int | None = None
    retrieved_count: int = Field(default=0, ge=0)
    unique_count: int = Field(default=0, ge=0)
    valid_count: int = Field(default=0, ge=0)
    invalid_count: int = Field(default=0, ge=0)


class JobSearchResult(BaseModel):
    """Normalized, deduplicated job search result with provenance."""

    postings: list[JobPosting] = Field(default_factory=list)
    provenance: SearchProvenance
    warnings: list[str] = Field(default_factory=list)
