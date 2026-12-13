"""Reliable MarketBrief narrative generation with bounded retries and fallback."""

import json
import time
from collections.abc import Sequence

from pydantic import ValidationError

from talent_scout.agent.llm.base import (
    BaseLLMClient,
    LLMConnectionError,
    LLMError,
    LLMResponseError,
)
from talent_scout.agent.schemas import RequestAnalysis, ResearchPlan
from talent_scout.analysis.schemas import MarketIntelligenceReport
from talent_scout.observability.logging import get_logger
from talent_scout.providers.jobs.schemas import JobPosting, SearchProvenance
from talent_scout.reporting.builder import build_market_brief_facts
from talent_scout.reporting.schemas import (
    BriefExecutiveSummary,
    BriefGenerationAudit,
    BriefNarrativeDraft,
    MarketBrief,
)

logger = get_logger(__name__)

_NARRATIVE_SYSTEM_PROMPT = """You are a Principal Talent Market Analyst writing an
executive summary for a validated Talent Market Brief.
Rules:
- Use ONLY the numbers, percentages, sample sizes, skills, and job_ids present in the
  provided deterministic facts JSON.
- NEVER invent counts, salary benchmarks, or job_ids.
- Every item in cited_job_ids MUST be an exact canonical_job_id from valid_job_ids.
- Clearly state material limitations and confidence level."""


def _validate_narrative_draft(draft: BriefNarrativeDraft, *, valid_job_ids: set[str]) -> list[str]:
    """Check factual consistency of LLM narrative against known evidence IDs."""
    errors: list[str] = []
    unknown_ids = [jid for jid in draft.cited_job_ids if jid not in valid_job_ids]
    if unknown_ids:
        errors.append(f"Narrative cited unknown job_id(s): {', '.join(unknown_ids[:5])}")
    return errors


async def generate_reliable_market_brief(
    *,
    user_query: str,
    intelligence: MarketIntelligenceReport,
    postings: Sequence[JobPosting],
    provenance_list: Sequence[SearchProvenance],
    llm: BaseLLMClient | None,
    request_analysis: RequestAnalysis | None = None,
    approved_plan: ResearchPlan | None = None,
    thread_id: str | None = None,
    report_id: str | None = None,
    application_version: str = "0.1.0",
    warnings: Sequence[str] = (),
    max_llm_retries: int = 2,
    min_postings_sufficient: int = 1,
    min_postings_complete: int = 5,
) -> MarketBrief:
    """Build deterministic MarketBrief facts and safely layer bounded-retry LLM narrative."""
    t_start = time.perf_counter()
    brief = build_market_brief_facts(
        user_query=user_query,
        intelligence=intelligence,
        postings=postings,
        provenance_list=provenance_list,
        request_analysis=request_analysis,
        approved_plan=approved_plan,
        thread_id=thread_id,
        report_id=report_id,
        application_version=application_version,
        warnings=warnings,
        min_postings_sufficient=min_postings_sufficient,
        min_postings_complete=min_postings_complete,
    )
    rid = brief.metadata.report_id

    logger.info(
        "report_generation_started",
        report_id=rid,
        thread_id=thread_id,
        report_status=brief.metadata.report_status,
    )
    logger.info(
        "analytics_accepted",
        report_id=rid,
        thread_id=thread_id,
        unique_postings=brief.market_overview.unique_postings_analysed,
    )

    if brief.metadata.report_status == "INSUFFICIENT_EVIDENCE":
        logger.warning(
            "report_rejected_for_insufficient_evidence",
            report_id=rid,
            thread_id=thread_id,
            unique_postings=brief.market_overview.unique_postings_analysed,
            duration_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
        )
        return brief

    if llm is None:
        logger.warning(
            "fallback_used",
            report_id=rid,
            thread_id=thread_id,
            failure_category="llm_not_configured",
        )
        return brief.model_copy(
            update={
                "generation_audit": BriefGenerationAudit(
                    attempt_count=0,
                    fallback_used=True,
                    failure_category="llm_not_configured",
                )
            }
        )

    valid_job_ids = {item.canonical_job_id for item in brief.evidence_appendix}
    facts_payload = {
        "report_status": brief.metadata.report_status,
        "overview": brief.market_overview.model_dump(mode="json"),
        "top_skills": [s.model_dump(mode="json") for s in brief.skills_intelligence.skills[:10]],
        "compensation": brief.compensation.model_dump(mode="json"),
        "insights": [i.model_dump(mode="json") for i in brief.insights],
        "confidence": brief.confidence.model_dump(mode="json"),
        "valid_job_ids": sorted(valid_job_ids)[:25],
    }
    base_prompt = (
        f"User query: {user_query}\n"
        f"Deterministic Facts JSON:\n{json.dumps(facts_payload, indent=2)}"
    )

    validation_feedback: list[str] = []
    failure_category: str | None = None
    attempts = 0

    for attempt_idx in range(max_llm_retries + 1):
        attempts = attempt_idx + 1
        logger.info(
            "llm_attempt_started",
            report_id=rid,
            thread_id=thread_id,
            attempt_count=attempts,
        )

        prompt = base_prompt
        if validation_feedback:
            prompt = (
                f"{base_prompt}\n\n"
                "Previous attempt failed validation. Fix these issues:\n"
                + "\n".join(f"- {err}" for err in validation_feedback)
            )

        try:
            draft = await llm.generate_structured(
                system_prompt=_NARRATIVE_SYSTEM_PROMPT,
                user_prompt=prompt,
                response_schema=BriefNarrativeDraft,
            )
        except LLMConnectionError as exc:
            failure_category = "llm_unavailable"
            logger.warning(
                "llm_attempt_failed",
                report_id=rid,
                thread_id=thread_id,
                attempt_count=attempts,
                failure_category=failure_category,
            )
            validation_feedback.append(str(exc))
            # Permanent/transport unavailability is not retried in the validation loop
            break
        except (LLMResponseError, LLMError, ValidationError, ValueError) as exc:
            failure_category = "malformed_output"
            err_msg = f"Schema/output validation error: {type(exc).__name__}"
            validation_feedback.append(err_msg)
            logger.warning(
                "llm_attempt_failed",
                report_id=rid,
                thread_id=thread_id,
                attempt_count=attempts,
                failure_category=failure_category,
            )
            logger.warning(
                "validation_failed",
                report_id=rid,
                thread_id=thread_id,
                attempt_count=attempts,
                failure_category=failure_category,
            )
            if attempt_idx < max_llm_retries:
                logger.info(
                    "retry_initiated",
                    report_id=rid,
                    thread_id=thread_id,
                    next_attempt=attempts + 1,
                )
            continue

        consistency_errors = _validate_narrative_draft(draft, valid_job_ids=valid_job_ids)
        if consistency_errors:
            failure_category = "factual_consistency_failed"
            validation_feedback.extend(consistency_errors)
            logger.warning(
                "validation_failed",
                report_id=rid,
                thread_id=thread_id,
                attempt_count=attempts,
                failure_category=failure_category,
            )
            if attempt_idx < max_llm_retries:
                logger.info(
                    "retry_initiated",
                    report_id=rid,
                    thread_id=thread_id,
                    next_attempt=attempts + 1,
                )
            continue

        # Success!
        final_brief = brief.model_copy(
            update={
                "executive_summary": BriefExecutiveSummary(
                    concise_findings=draft.concise_findings,
                    major_market_observations=draft.major_market_observations,
                    notable_skill_demand=draft.notable_skill_demand,
                    material_limitations=draft.material_limitations,
                    confidence_summary=draft.confidence_summary,
                    is_fallback_narrative=False,
                ),
                "generation_audit": BriefGenerationAudit(
                    attempt_count=attempts,
                    fallback_used=False,
                ),
            }
        )
        logger.info(
            "report_completed",
            report_id=rid,
            thread_id=thread_id,
            attempt_count=attempts,
            report_status=final_brief.metadata.report_status,
            duration_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
        )
        return final_brief

    # Exhausted retries or permanent error -> safe deterministic fallback
    logger.warning(
        "fallback_used",
        report_id=rid,
        thread_id=thread_id,
        attempt_count=attempts,
        failure_category=failure_category or "unknown",
    )
    fallback_brief = brief.model_copy(
        update={
            "generation_audit": BriefGenerationAudit(
                attempt_count=attempts,
                fallback_used=True,
                failure_category=failure_category,
                validation_errors=validation_feedback,
            ),
            "warnings": [
                *brief.warnings,
                "LLM narrative generation fell back to deterministic summary "
                f"({failure_category}).",
            ],
        }
    )
    logger.info(
        "report_completed",
        report_id=rid,
        thread_id=thread_id,
        attempt_count=attempts,
        report_status=fallback_brief.metadata.report_status,
        fallback_used=True,
        duration_ms=round((time.perf_counter() - t_start) * 1000.0, 2),
    )
    return fallback_brief
