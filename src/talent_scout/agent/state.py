"""Typed LangGraph state definition for Talent Market Scout."""

from typing import Any, Literal

from typing_extensions import TypedDict

from talent_scout.agent.schemas import (
    ApprovalDecisionType,
    ApprovalRequest,
    ApprovalStatus,
    EvidenceReference,
    JobSkillExtraction,
    MarketMetrics,
    MarketReport,
    PlannedSearchQuery,
    RequestAnalysis,
    ResearchPlan,
)
from talent_scout.analysis.schemas import MarketIntelligenceReport
from talent_scout.providers.jobs.schemas import JobPosting, SearchProvenance
from talent_scout.reporting.schemas import MarketBrief

ExecutionStatus = Literal[
    "initialized",
    "request_rejected",
    "planned",
    "awaiting_approval",
    "approved",
    "rejected",
    "retrieved",
    "no_jobs_found",
    "retrieval_failed",
    "skills_extracted",
    "analyzed",
    "completed",
    "failed",
]


class AgentState(TypedDict, total=False):
    """Explicitly typed LangGraph state shared across workflow nodes.

    Contains no API secrets, raw credentials, or unbounded prompt history.
    """

    thread_id: str
    request_id: str
    user_query: str
    request_analysis: RequestAnalysis | None
    research_plan: ResearchPlan | None
    approved_plan: ResearchPlan | None
    search_queries: list[PlannedSearchQuery]
    max_jobs_override: int | None
    approval_status: ApprovalStatus
    approval_request: ApprovalRequest | None
    approval_decision: ApprovalDecisionType | None
    approval_reason: str | None
    checkpoint_metadata: dict[str, Any]
    retrieved_jobs: list[JobPosting]
    retrieval_provenance: list[SearchProvenance]
    extracted_skills: list[JobSkillExtraction]
    market_metrics: MarketMetrics | None
    intelligence_report: MarketIntelligenceReport | None
    evidence: list[EvidenceReference]
    report: MarketReport | None
    market_brief: MarketBrief | None
    warnings: list[str]
    errors: list[str]
    execution_status: ExecutionStatus
