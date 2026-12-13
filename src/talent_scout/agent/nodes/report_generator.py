"""LangGraph node for generating the MarketReport and versioned MarketBrief."""

import json
from collections.abc import Callable, Coroutine
from datetime import UTC, datetime
from typing import Any

from talent_scout.agent.llm.base import BaseLLMClient, LLMError
from talent_scout.agent.prompts import REPORT_GENERATION_SYSTEM_PROMPT
from talent_scout.agent.schemas import MarketReport, MarketReportNarrative
from talent_scout.agent.state import AgentState
from talent_scout.observability.logging import get_logger
from talent_scout.reporting.generator import generate_reliable_market_brief

logger = get_logger(__name__)


def make_generate_report_node(
    llm: BaseLLMClient,
    *,
    max_llm_retries: int = 2,
    min_postings_sufficient: int = 1,
    min_postings_complete: int = 5,
    application_version: str = "0.1.0",
) -> Callable[[AgentState], Coroutine[Any, Any, dict[str, Any]]]:
    """Create the report generation node bound to an LLM client."""

    async def generate_report(state: AgentState) -> dict[str, Any]:
        request_id = state.get("request_id", "unknown")
        thread_id = state.get("thread_id")
        user_query = state.get("user_query", "")
        metrics = state.get("market_metrics")
        intelligence = state.get("intelligence_report")
        postings = state.get("retrieved_jobs") or []
        provenance_list = state.get("retrieval_provenance") or []
        evidence = state.get("evidence") or []
        warnings = list(state.get("warnings") or [])

        if metrics is None:
            return {
                "errors": [*(state.get("errors") or []), "Missing market_metrics for report."],
                "execution_status": "failed",
            }

        market_brief = None
        if intelligence is not None:
            market_brief = await generate_reliable_market_brief(
                user_query=user_query,
                intelligence=intelligence,
                postings=postings,
                provenance_list=provenance_list,
                llm=llm,
                request_analysis=state.get("request_analysis"),
                approved_plan=state.get("approved_plan") or state.get("research_plan"),
                thread_id=thread_id,
                application_version=application_version,
                warnings=warnings,
                max_llm_retries=max_llm_retries,
                min_postings_sufficient=min_postings_sufficient,
                min_postings_complete=min_postings_complete,
            )

        evidence_preview = [item.model_dump() for item in evidence[:25]]
        intelligence_section = (
            f"\nDeterministic MarketIntelligenceReport JSON:\n"
            f"{intelligence.model_dump_json(indent=2)}\n"
            if intelligence is not None
            else ""
        )
        user_prompt = (
            f"User query: {user_query}\n"
            f"Deterministic MarketMetrics JSON:\n{metrics.model_dump_json(indent=2)}\n"
            f"{intelligence_section}"
            f"Warnings:\n{json.dumps(warnings)}\n"
            f"Evidence references (sample up to 25):\n{json.dumps(evidence_preview, indent=2)}"
        )

        try:
            narrative = await llm.generate_structured(
                system_prompt=REPORT_GENERATION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=MarketReportNarrative,
            )
        except (LLMError, ValueError) as exc:
            logger.warning(
                "report_generation_failed",
                request_id=request_id,
                error=str(exc),
            )
            if market_brief is not None:
                fallback_narrative = MarketReportNarrative(
                    executive_summary=" ".join(market_brief.executive_summary.concise_findings),
                    research_scope_and_methodology=(market_brief.methodology.salary_methodology),
                    job_market_snapshot=(
                        f"{market_brief.market_overview.unique_postings_analysed} "
                        "unique postings analysed."
                    ),
                    most_requested_skills_summary=(
                        market_brief.executive_summary.notable_skill_demand
                    ),
                    skill_combinations_summary=(
                        "See MarketBrief skills_intelligence for pair/triple counts."
                    ),
                    experience_and_hiring_requirements=market_brief.experience.methodology_note,
                    salary_insights=(
                        market_brief.compensation.insufficient_data_reason
                        or "See MarketBrief compensation groups."
                    ),
                    location_and_employer_insights=(
                        f"{market_brief.employers.unique_employer_count} unique employers observed."
                    ),
                    data_limitations=market_brief.executive_summary.material_limitations,
                )
                report = MarketReport(
                    request_id=request_id,
                    user_query=user_query,
                    generated_at=datetime.now(UTC),
                    metrics=metrics,
                    narrative=fallback_narrative,
                    evidence_references=evidence,
                    warnings=market_brief.warnings,
                    metadata={
                        "llm_provider": llm.provider_name,
                        "llm_model": llm.model_name,
                        "fallback_used": True,
                        "intelligence": intelligence.model_dump(mode="json")
                        if intelligence is not None
                        else None,
                    },
                )
                return {
                    "report": report,
                    "market_brief": market_brief,
                    "warnings": market_brief.warnings,
                    "execution_status": "completed",
                }
            return {
                "errors": [*(state.get("errors") or []), f"Report generation failed: {exc}"],
                "execution_status": "failed",
            }

        report = MarketReport(
            request_id=request_id,
            user_query=user_query,
            generated_at=datetime.now(UTC),
            metrics=metrics,
            narrative=narrative,
            evidence_references=evidence,
            warnings=warnings,
            metadata={
                "llm_provider": llm.provider_name,
                "llm_model": llm.model_name,
                "intelligence": (
                    intelligence.model_dump(mode="json") if intelligence is not None else None
                ),
            },
        )

        return {
            "report": report,
            "market_brief": market_brief,
            "execution_status": "completed",
        }

    return generate_report
