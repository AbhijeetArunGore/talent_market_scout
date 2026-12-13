"""LangGraph StateGraph construction, routing, and execution entrypoint."""

import asyncio
from typing import Any, cast
from uuid import uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from talent_scout.agent.llm.base import BaseLLMClient
from talent_scout.agent.nodes import (
    analyze_market_node,
    make_analyze_request_node,
    make_extract_skills_node,
    make_generate_report_node,
    make_human_approval_node,
    make_plan_research_node,
    make_retrieve_jobs_node,
    make_validate_plan_node,
    validate_report_node,
)
from talent_scout.agent.state import AgentState
from talent_scout.config.settings import Settings, get_settings
from talent_scout.observability.logging import get_logger
from talent_scout.providers.jobs.base import BaseJobProvider

logger = get_logger(__name__)


def route_after_request_analysis(state: AgentState) -> str:
    """Route to planning only when the request is valid."""
    if state.get("execution_status") in {"request_rejected", "failed"}:
        return END
    analysis = state.get("request_analysis")
    if analysis is None or not analysis.is_valid:
        return END
    return "plan_research"


def route_after_research_planning(
    state: AgentState,
) -> str:
    """Route to validation/retrieval only when a valid research plan exists."""
    if state.get("execution_status") == "failed" or not state.get("search_queries"):
        return END
    return "next"


def route_after_plan_validation(state: AgentState) -> str:
    """Route to human_approval unless plan validation failed."""
    if state.get("execution_status") == "failed" or state.get("approval_request") is None:
        return END
    return "human_approval"


def route_after_approval(state: AgentState) -> str:
    """Route based on validated human approval decision."""
    approval_status = state.get("approval_status")
    if approval_status == "approved" and state.get("execution_status") == "approved":
        return "retrieve_jobs"
    if approval_status == "revision_required":
        return "human_approval"
    return END


def route_after_job_retrieval(state: AgentState) -> str:
    """Route to skill extraction only when at least one job posting was retrieved."""
    if state.get("execution_status") in {"no_jobs_found", "retrieval_failed", "failed"}:
        return END
    if not state.get("retrieved_jobs"):
        return END
    return "extract_skills"


def route_after_skill_extraction(state: AgentState) -> str:
    """Route to analytics unless skill extraction failed fatally."""
    if state.get("execution_status") == "failed":
        return END
    return "analyze_market"


def route_after_report_generation(state: AgentState) -> str:
    """Route to validation only when a report was generated."""
    if state.get("execution_status") == "failed" or state.get("report") is None:
        return END
    return "validate_report"


def build_market_scout_graph(
    *,
    provider: BaseJobProvider,
    llm: BaseLLMClient,
    settings: Settings | None = None,
    require_approval: bool = False,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> CompiledStateGraph[AgentState, Any, Any, Any]:
    """Build and compile the Talent Market Scout LangGraph StateGraph."""
    resolved = settings or get_settings()

    workflow: StateGraph[AgentState] = StateGraph(AgentState)

    workflow.add_node("analyze_request", cast(Any, make_analyze_request_node(llm)))
    workflow.add_node(
        "plan_research",
        cast(
            Any,
            make_plan_research_node(
                llm,
                max_search_queries=resolved.agent_max_search_queries,
            ),
        ),
    )
    workflow.add_node(
        "retrieve_jobs",
        cast(
            Any,
            make_retrieve_jobs_node(
                provider,
                max_jobs=resolved.agent_max_jobs,
                results_per_page=resolved.adzuna_results_per_page,
                max_pages_per_query=min(2, resolved.adzuna_max_pages),
            ),
        ),
    )
    workflow.add_node("extract_skills", cast(Any, make_extract_skills_node(llm)))
    workflow.add_node("analyze_market", analyze_market_node)
    workflow.add_node(
        "generate_report",
        cast(
            Any,
            make_generate_report_node(
                llm,
                max_llm_retries=resolved.report_max_llm_retries,
                min_postings_sufficient=resolved.report_min_postings_sufficient,
                min_postings_complete=resolved.report_min_postings_complete,
                application_version=resolved.app_version,
            ),
        ),
    )
    workflow.add_node("validate_report", validate_report_node)

    workflow.add_edge(START, "analyze_request")
    workflow.add_conditional_edges(
        "analyze_request",
        route_after_request_analysis,
        {"plan_research": "plan_research", END: END},
    )

    if require_approval:
        workflow.add_node(
            "validate_plan",
            cast(
                Any,
                make_validate_plan_node(
                    max_search_queries=resolved.agent_max_search_queries,
                    max_jobs=resolved.agent_max_jobs,
                ),
            ),
        )
        workflow.add_node(
            "human_approval",
            cast(
                Any,
                make_human_approval_node(
                    max_search_queries=resolved.agent_max_search_queries,
                    max_jobs=resolved.agent_max_jobs,
                ),
            ),
        )
        workflow.add_conditional_edges(
            "plan_research",
            route_after_research_planning,
            {"next": "validate_plan", END: END},
        )
        workflow.add_conditional_edges(
            "validate_plan",
            route_after_plan_validation,
            {"human_approval": "human_approval", END: END},
        )
        workflow.add_conditional_edges(
            "human_approval",
            route_after_approval,
            {
                "retrieve_jobs": "retrieve_jobs",
                "human_approval": "human_approval",
                END: END,
            },
        )
    else:
        workflow.add_conditional_edges(
            "plan_research",
            route_after_research_planning,
            {"next": "retrieve_jobs", END: END},
        )

    workflow.add_conditional_edges(
        "retrieve_jobs",
        route_after_job_retrieval,
        {"extract_skills": "extract_skills", END: END},
    )
    workflow.add_conditional_edges(
        "extract_skills",
        route_after_skill_extraction,
        {"analyze_market": "analyze_market", END: END},
    )
    workflow.add_edge("analyze_market", "generate_report")
    workflow.add_conditional_edges(
        "generate_report",
        route_after_report_generation,
        {"validate_report": "validate_report", END: END},
    )
    workflow.add_edge("validate_report", END)

    return workflow.compile(checkpointer=checkpointer)


async def run_market_research(
    query: str,
    *,
    provider: BaseJobProvider,
    llm: BaseLLMClient,
    settings: Settings | None = None,
    request_id: str | None = None,
) -> AgentState:
    """Execute the compiled Talent Market Scout workflow with bounded timeout."""
    resolved = settings or get_settings()
    run_id = request_id or str(uuid4())

    graph = build_market_scout_graph(provider=provider, llm=llm, settings=resolved)
    initial_state: AgentState = {
        "request_id": run_id,
        "user_query": query,
        "warnings": [],
        "errors": [],
        "execution_status": "initialized",
    }

    logger.info("market_research_started", request_id=run_id)
    try:
        final_state = await asyncio.wait_for(
            graph.ainvoke(
                initial_state,
                config={"recursion_limit": resolved.agent_max_iterations},
            ),
            timeout=resolved.agent_execution_timeout,
        )
    except TimeoutError:
        logger.error(
            "market_research_timed_out",
            request_id=run_id,
            timeout_seconds=resolved.agent_execution_timeout,
        )
        return {
            **initial_state,
            "errors": [f"Market research exceeded timeout of {resolved.agent_execution_timeout}s."],
            "execution_status": "failed",
        }

    typed_state = cast(AgentState, final_state)
    logger.info(
        "market_research_finished",
        request_id=run_id,
        execution_status=typed_state.get("execution_status"),
        unique_jobs=len(typed_state.get("retrieved_jobs") or []),
    )
    return typed_state
