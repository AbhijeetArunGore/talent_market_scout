"""Request and response schemas for /api/v1/research endpoints."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from talent_scout.agent.schemas import (
    ApprovalDecisionType,
    ApprovalRequest,
    ApprovalStatus,
    PlanEdits,
)
from talent_scout.reporting.schemas import MarketBrief


class CreateResearchRequest(BaseModel):
    """Validated user hiring-market research request."""

    job_role: str = Field(min_length=2, max_length=150)
    skills: list[str] = Field(default_factory=list, max_length=20)
    locations: list[str] = Field(default_factory=list, max_length=10)
    country: str = Field(default="in", min_length=2, max_length=2)
    experience_level: str | None = Field(default=None, max_length=80)
    employment_type: str | None = Field(default=None, max_length=80)
    date_filter_days: int | None = Field(default=None, ge=1, le=365)
    salary_min: float | None = Field(default=None, ge=0.0)
    salary_max: float | None = Field(default=None, ge=0.0)
    max_results: int = Field(default=50, ge=1, le=250)
    instructions: str | None = Field(default=None, max_length=1000)

    @field_validator("job_role")
    @classmethod
    def clean_role(cls, value: str) -> str:
        """Collapse whitespace and reject blank roles."""
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("job_role must contain at least 2 non-space characters.")
        return cleaned

    @field_validator("skills", "locations")
    @classmethod
    def clean_string_list(cls, value: list[str]) -> list[str]:
        """Strip whitespace, drop blanks, and bound item length."""
        cleaned: list[str] = []
        for item in value:
            norm = " ".join(item.split())
            if norm:
                if len(norm) > 100:
                    raise ValueError("List items must be <= 100 characters.")
                cleaned.append(norm)
        return cleaned

    @field_validator("country")
    @classmethod
    def clean_country(cls, value: str) -> str:
        """Normalize ISO country code."""
        norm = value.strip().lower()
        if not norm.isalpha() or len(norm) != 2:
            raise ValueError("country must be a 2-letter alphabetic ISO code.")
        return norm

    @model_validator(mode="after")
    def validate_salary_bounds(self) -> "CreateResearchRequest":
        """Ensure salary_max >= salary_min when both are provided."""
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_max < self.salary_min
        ):
            raise ValueError("salary_max must be >= salary_min.")
        return self

    def to_natural_language_query(self) -> str:
        """Format structured request fields into a clear research prompt."""
        parts = [f"Analyse the hiring market for {self.job_role} roles"]
        if self.locations:
            parts.append(f"in {', '.join(self.locations)}")
        parts.append(f"(country={self.country})")
        if self.skills:
            parts.append(f"focusing on skills: {', '.join(self.skills)}")
        if self.experience_level:
            parts.append(f"at {self.experience_level} experience level")
        if self.employment_type:
            parts.append(f"for {self.employment_type} employment")
        if self.date_filter_days:
            parts.append(f"within the last {self.date_filter_days} days")
        if self.salary_min is not None or self.salary_max is not None:
            parts.append(
                f"with salary range {self.salary_min or 0}..{self.salary_max or 'unbounded'}"
            )
        if self.instructions:
            parts.append(f"Additional instructions: {self.instructions}")
        return ". ".join(parts) + "."


class CreateResearchResponse(BaseModel):
    """Response returned after starting a research thread."""

    thread_id: str
    status: str
    created_at: datetime
    next_required_action: Literal["approve_plan", "none"]
    approval_request: ApprovalRequest | None = None
    message: str


class ResearchStatusApiResponse(BaseModel):
    """Safe status summary without exposing internal LangGraph state."""

    thread_id: str
    workflow_status: str
    current_stage: str
    approval_required: bool
    approval_status: ApprovalStatus | None = None
    approval_request: ApprovalRequest | None = None
    has_report: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None
    warnings: list[str] = Field(default_factory=list)
    safe_error: str | None = None


class ApprovalActionRequest(BaseModel):
    """Human decision payload for POST /api/v1/research/{thread_id}/approve."""

    decision: ApprovalDecisionType
    reason: str | None = Field(default=None, max_length=500)
    edits: PlanEdits | None = None


class ApprovalActionResponse(BaseModel):
    """Response returned after submitting an approval, edit, or rejection."""

    thread_id: str
    status: str
    approval_status: ApprovalStatus | None = None
    message: str
    next_required_action: Literal["poll_status", "approve_plan", "none"]
    approval_request: ApprovalRequest | None = None


class ReportApiResponse(BaseModel):
    """Structured MarketBrief API response."""

    thread_id: str
    report_status: str
    market_brief: MarketBrief
    metadata: dict[str, Any] = Field(default_factory=dict)


class ResearchHistoryItem(BaseModel):
    """Summary item for paginated GET /api/v1/research history."""

    thread_id: str
    lifecycle_status: str
    current_stage: str
    approval_status: str | None = None
    execution_attempt: int = 0
    created_at: datetime
    updated_at: datetime


class ResearchHistoryResponse(BaseModel):
    """Paginated research history response."""

    items: list[ResearchHistoryItem] = Field(default_factory=list)
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
