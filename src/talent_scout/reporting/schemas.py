"""Versioned MarketBrief v1.0.0 Pydantic contract."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from talent_scout.agent.schemas import ResearchPlan, SkillFrequency
from talent_scout.analysis.schemas import (
    CompensationReport,
    ConfidencePolicyReport,
    DeterministicInsight,
    EmployerReport,
    ExperienceReport,
    GeographyReport,
    SkillPairStats,
    SkillTripleStats,
)

MARKET_BRIEF_SCHEMA_VERSION = "1.0.0"

ReportStatus = Literal[
    "COMPLETE",
    "PARTIAL",
    "INSUFFICIENT_EVIDENCE",
    "GENERATION_FAILED",
    "RESEARCH_REJECTED",
]


class BriefMetadata(BaseModel):
    """Report provenance and versioning metadata."""

    report_id: str = Field(min_length=1)
    schema_version: str = MARKET_BRIEF_SCHEMA_VERSION
    generated_at: datetime
    research_thread_id: str | None = None
    application_version: str = "0.1.0"
    report_status: ReportStatus
    data_as_of: datetime
    source_attribution: str


class BriefResearchScope(BaseModel):
    """Approved research parameters, filters, exclusions, and assumptions."""

    original_user_query: str = Field(min_length=1)
    approved_research_plan: ResearchPlan | None = None
    role_filters: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    experience_level: str | None = None
    employment_type: str | None = None
    date_range: str | None = None
    salary_filters: str | None = None
    applied_exclusions: dict[str, int] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)


class BriefNarrativeDraft(BaseModel):
    """Strict schema for LLM-synthesized narrative sections (zero numeric authority)."""

    model_config = ConfigDict(extra="forbid")

    concise_findings: list[str] = Field(min_length=1)
    major_market_observations: list[str] = Field(default_factory=list)
    notable_skill_demand: str = Field(min_length=1)
    material_limitations: list[str] = Field(min_length=1)
    confidence_summary: str = Field(min_length=1)
    cited_job_ids: list[str] = Field(default_factory=list)


class BriefExecutiveSummary(BaseModel):
    """Validated executive summary (LLM-generated or deterministic fallback)."""

    concise_findings: list[str] = Field(default_factory=list)
    major_market_observations: list[str] = Field(default_factory=list)
    notable_skill_demand: str = Field(min_length=1)
    material_limitations: list[str] = Field(default_factory=list)
    confidence_summary: str = Field(min_length=1)
    is_fallback_narrative: bool = False


class BriefMarketOverview(BaseModel):
    """Deterministic overview of retrieved and analysed postings."""

    postings_retrieved: int = Field(ge=0)
    unique_postings_analysed: int = Field(ge=0)
    duplicate_count: int = Field(ge=0)
    excluded_records: dict[str, int] = Field(default_factory=dict)
    unique_employers: int = Field(ge=0)
    geographic_coverage: dict[str, int] = Field(default_factory=dict)
    posting_recency_distribution: dict[str, int] = Field(default_factory=dict)


class BriefSkillsIntelligence(BaseModel):
    """Deterministic skill demand and co-occurrence section."""

    taxonomy_version: str
    extraction_coverage_pct: float = Field(ge=0.0, le=100.0)
    skills: list[SkillFrequency] = Field(default_factory=list)
    skill_pairs: list[SkillPairStats] = Field(default_factory=list)
    skill_triples: list[SkillTripleStats] = Field(default_factory=list)


class BriefEvidenceItem(BaseModel):
    """Traceable job-posting record in the evidence appendix."""

    source_provider: str
    source_job_id: str | None = None
    canonical_job_id: str
    employer: str | None = None
    job_title: str
    location: str | None = None
    original_url: str | None = None
    created_at: datetime | None = None
    retrieved_at: datetime
    snippet: str | None = None
    inclusion_status: Literal["included", "excluded"] = "included"


class BriefMethodology(BaseModel):
    """Documented analytical methodology and policy versions."""

    deduplication_method: str
    salary_methodology: str
    skill_taxonomy_version: str
    recency_reference_timestamp: datetime
    confidence_policy_version: str = "1.0.0"
    analytical_assumptions: list[str] = Field(default_factory=list)


class BriefGenerationAudit(BaseModel):
    """Audit trail for narrative generation attempts and fallback behaviour."""

    attempt_count: int = Field(ge=0)
    fallback_used: bool = False
    failure_category: str | None = None
    validation_errors: list[str] = Field(default_factory=list)


class MarketBrief(BaseModel):
    """Client-ready, versioned Talent Market Brief."""

    metadata: BriefMetadata
    research_scope: BriefResearchScope
    executive_summary: BriefExecutiveSummary
    market_overview: BriefMarketOverview
    skills_intelligence: BriefSkillsIntelligence
    compensation: CompensationReport
    experience: ExperienceReport
    geography: GeographyReport
    employers: EmployerReport
    insights: list[DeterministicInsight] = Field(default_factory=list)
    confidence: ConfidencePolicyReport
    evidence_appendix: list[BriefEvidenceItem] = Field(default_factory=list)
    methodology: BriefMethodology
    generation_audit: BriefGenerationAudit
    warnings: list[str] = Field(default_factory=list)


def export_market_brief_json_schema() -> dict[str, Any]:
    """Generate the JSON Schema for the MarketBrief v1.0.0 contract."""
    return MarketBrief.model_json_schema()
