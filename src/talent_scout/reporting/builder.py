"""Deterministic MarketBrief fact builder, abstention rules, and fallback summary."""

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import uuid4

from talent_scout.agent.schemas import RequestAnalysis, ResearchPlan
from talent_scout.analysis.schemas import MarketIntelligenceReport
from talent_scout.providers.jobs.schemas import JobPosting, SearchProvenance
from talent_scout.reporting.schemas import (
    MARKET_BRIEF_SCHEMA_VERSION,
    BriefEvidenceItem,
    BriefExecutiveSummary,
    BriefGenerationAudit,
    BriefMarketOverview,
    BriefMetadata,
    BriefMethodology,
    BriefResearchScope,
    BriefSkillsIntelligence,
    MarketBrief,
    ReportStatus,
)

_MAX_SNIPPET_CHARS = 240


def _truncate_snippet(text: str | None) -> str | None:
    if not text:
        return None
    collapsed = " ".join(text.split())
    if len(collapsed) <= _MAX_SNIPPET_CHARS:
        return collapsed
    return f"{collapsed[: _MAX_SNIPPET_CHARS - 3]}..."


def determine_report_status(
    *,
    intelligence: MarketIntelligenceReport,
    min_postings_sufficient: int = 1,
    min_postings_complete: int = 5,
    has_partial_provider_failure: bool = False,
) -> ReportStatus:
    """Evaluate explicit abstention and completeness rules from deterministic metrics."""
    n = intelligence.data_quality.unique_records
    if n == 0 or n < min_postings_sufficient:
        return "INSUFFICIENT_EVIDENCE"

    is_partial = (
        n < min_postings_complete
        or has_partial_provider_failure
        or intelligence.compensation.postings_with_valid_salary == 0
        or intelligence.data_quality.missing_description_rate_pct > 50.0
    )
    return "PARTIAL" if is_partial else "COMPLETE"


def build_deterministic_fallback_summary(
    *,
    intelligence: MarketIntelligenceReport,
    report_status: ReportStatus,
    warnings: Sequence[str],
) -> BriefExecutiveSummary:
    """Build an honest, deterministic summary when LLM narrative is skipped or fails."""
    n = intelligence.data_quality.unique_records
    if report_status == "INSUFFICIENT_EVIDENCE":
        return BriefExecutiveSummary(
            concise_findings=[
                f"Insufficient evidence: only {n} unique posting(s) were available for analysis."
            ],
            major_market_observations=[
                "Market conclusions are withheld to avoid extrapolating from "
                "an insufficient sample."
            ],
            notable_skill_demand="No reliable skill demand ranking could be established.",
            material_limitations=[
                *intelligence.confidence.limitations,
                *warnings,
            ],
            confidence_summary=(
                f"Overall confidence: {intelligence.confidence.overall_label} "
                f"(score={intelligence.confidence.overall_score})."
            ),
            is_fallback_narrative=True,
        )

    findings = [ins.description for ins in intelligence.insights] or [
        f"Analysed {n} unique job posting(s) across "
        f"{intelligence.employers.unique_employer_count} employer(s)."
    ]
    top_skills = ", ".join(
        f"{s.skill} ({s.prevalence_pct}%)" for s in intelligence.skill_frequencies[:5]
    )
    skill_summary = (
        f"Top observed skills in sampled postings: {top_skills}."
        if top_skills
        else "No normalized skills were extracted from available descriptions."
    )
    observations = [
        f"Retrieved {intelligence.data_quality.total_retrieved_records} records "
        f"({n} unique after deduplication).",
        intelligence.compensation.insufficient_data_reason
        or (
            "Valid salary observations: "
            f"{intelligence.compensation.postings_with_valid_salary}/{n} "
            f"({intelligence.compensation.observed_salary_pct}% observed, "
            f"{intelligence.compensation.predicted_salary_pct}% predicted)."
        ),
    ]
    limitations = [*intelligence.confidence.limitations]
    if report_status == "PARTIAL":
        limitations.append(
            "Report status is PARTIAL due to sample size, missing salary/description "
            "coverage, or upstream warnings."
        )

    return BriefExecutiveSummary(
        concise_findings=findings,
        major_market_observations=observations,
        notable_skill_demand=skill_summary,
        material_limitations=limitations,
        confidence_summary=(
            f"Overall confidence: {intelligence.confidence.overall_label} "
            f"(score={intelligence.confidence.overall_score})."
        ),
        is_fallback_narrative=True,
    )


def build_market_brief_facts(
    *,
    user_query: str,
    intelligence: MarketIntelligenceReport,
    postings: Sequence[JobPosting],
    provenance_list: Sequence[SearchProvenance],
    request_analysis: RequestAnalysis | None = None,
    approved_plan: ResearchPlan | None = None,
    thread_id: str | None = None,
    report_id: str | None = None,
    application_version: str = "0.1.0",
    warnings: Sequence[str] = (),
    min_postings_sufficient: int = 1,
    min_postings_complete: int = 5,
    generated_at: datetime | None = None,
) -> MarketBrief:
    """Assemble all deterministic MarketBrief sections prior to optional LLM narrative."""
    now_utc = generated_at or datetime.now(UTC)
    resolved_report_id = report_id or f"brief-{uuid4().hex[:12]}"
    has_partial_failure = any("failed" in w.lower() for w in warnings)

    report_status = determine_report_status(
        intelligence=intelligence,
        min_postings_sufficient=min_postings_sufficient,
        min_postings_complete=min_postings_complete,
        has_partial_provider_failure=has_partial_failure,
    )

    providers_used = sorted({p.provider for p in provenance_list} or {"unknown"})
    attribution = (
        "Data retrieved via The Adzuna API (https://www.adzuna.in/)"
        if "adzuna" in providers_used
        else (
            f"Data retrieved via {', '.join(providers_used)} provider(s) "
            "(non-production/test fixture)."
        )
    )

    data_as_of = (
        max(p.retrieved_at for p in postings)
        if postings
        else (provenance_list[-1].retrieved_at if provenance_list else now_utc)
    )

    locations: list[str] = []
    if approved_plan and approved_plan.target_geography:
        locations.append(approved_plan.target_geography)
    if approved_plan:
        for q in approved_plan.search_queries:
            if q.location and q.location not in locations:
                locations.append(q.location)

    assumptions = [
        "Retrieved postings represent an API search snapshot, not the complete labor market.",
        "Adzuna search descriptions are snippets and may omit full skill requirements.",
    ]
    if report_status == "PARTIAL":
        assumptions.append("Some evidence dimensions are incomplete; see material limitations.")

    evidence_items = [
        BriefEvidenceItem(
            source_provider=p.source,
            source_job_id=p.source_job_id,
            canonical_job_id=p.id,
            employer=p.company,
            job_title=p.title,
            location=p.location,
            original_url=str(p.source_url) if p.source_url else None,
            created_at=p.created_at,
            retrieved_at=p.retrieved_at,
            snippet=_truncate_snippet(p.description),
            inclusion_status="included",
        )
        for p in postings
    ]

    extraction_coverage = (
        round(
            (
                next(
                    (
                        d.score
                        for d in intelligence.confidence.dimensions
                        if d.name == "extraction_coverage"
                    ),
                    0.0,
                )
            )
            * 100.0,
            2,
        )
        if intelligence.data_quality.unique_records > 0
        else 0.0
    )

    fallback_summary = build_deterministic_fallback_summary(
        intelligence=intelligence,
        report_status=report_status,
        warnings=warnings,
    )

    return MarketBrief(
        metadata=BriefMetadata(
            report_id=resolved_report_id,
            schema_version=MARKET_BRIEF_SCHEMA_VERSION,
            generated_at=now_utc,
            research_thread_id=thread_id,
            application_version=application_version,
            report_status=report_status,
            data_as_of=data_as_of,
            source_attribution=attribution,
        ),
        research_scope=BriefResearchScope(
            original_user_query=user_query,
            approved_research_plan=approved_plan,
            role_filters=approved_plan.target_roles if approved_plan else [],
            locations=locations,
            skills=(request_analysis.skills_or_technologies if request_analysis else []),
            experience_level=(approved_plan.experience_level if approved_plan else None),
            employment_type=(approved_plan.employment_type if approved_plan else None),
            applied_exclusions=intelligence.data_quality.excluded_records_by_reason,
            assumptions=assumptions,
        ),
        executive_summary=fallback_summary,
        market_overview=BriefMarketOverview(
            postings_retrieved=intelligence.data_quality.total_retrieved_records,
            unique_postings_analysed=intelligence.data_quality.unique_records,
            duplicate_count=intelligence.data_quality.duplicate_count,
            excluded_records=intelligence.data_quality.excluded_records_by_reason,
            unique_employers=intelligence.employers.unique_employer_count,
            geographic_coverage=intelligence.geography.city_counts,
            posting_recency_distribution={b.label: b.count for b in intelligence.recency.buckets},
        ),
        skills_intelligence=BriefSkillsIntelligence(
            taxonomy_version=intelligence.taxonomy_version,
            extraction_coverage_pct=extraction_coverage,
            skills=intelligence.skill_frequencies,
            skill_pairs=intelligence.skill_pairs,
            skill_triples=intelligence.skill_triples,
        ),
        compensation=intelligence.compensation,
        experience=intelligence.experience,
        geography=intelligence.geography,
        employers=intelligence.employers,
        insights=intelligence.insights,
        confidence=intelligence.confidence,
        evidence_appendix=evidence_items,
        methodology=BriefMethodology(
            deduplication_method=(
                "Primary key (source, source_job_id) with SHA-256 fallback on "
                "(source, title, company, location, source_url)."
            ),
            salary_methodology=intelligence.compensation.methodology_note,
            skill_taxonomy_version=intelligence.taxonomy_version,
            recency_reference_timestamp=intelligence.recency.reference_timestamp,
            analytical_assumptions=assumptions,
        ),
        generation_audit=BriefGenerationAudit(attempt_count=0, fallback_used=False),
        warnings=list(warnings),
    )
