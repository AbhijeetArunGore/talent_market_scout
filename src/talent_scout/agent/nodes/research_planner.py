"""LangGraph node for generating a bounded, validated ResearchPlan."""

from collections.abc import Callable, Coroutine
from typing import Any

from talent_scout.agent.llm.base import BaseLLMClient, LLMError
from talent_scout.agent.prompts import RESEARCH_PLANNING_SYSTEM_PROMPT
from talent_scout.agent.schemas import ResearchPlan
from talent_scout.agent.state import AgentState
from talent_scout.observability.logging import get_logger

logger = get_logger(__name__)


def make_plan_research_node(
    llm: BaseLLMClient,
    *,
    max_search_queries: int = 3,
) -> Callable[[AgentState], Coroutine[Any, Any, dict[str, Any]]]:
    """Create the research planning node bound to an LLM client."""

    async def plan_research(state: AgentState) -> dict[str, Any]:
        analysis = state.get("request_analysis")
        user_query = state.get("user_query", "")
        request_id = state.get("request_id", "unknown")

        if analysis is None or not analysis.is_valid:
            return {
                "errors": ["Cannot plan research without a valid request analysis."],
                "execution_status": "failed",
            }

        user_prompt = (
            f"Original request: {user_query}\n"
            f"Maximum search queries allowed: {max_search_queries}\n"
            f"RequestAnalysis JSON:\n{analysis.model_dump_json(indent=2)}"
        )

        try:
            plan = await llm.generate_structured(
                system_prompt=RESEARCH_PLANNING_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_schema=ResearchPlan,
            )
        except (LLMError, ValueError) as exc:
            logger.warning(
                "research_planning_failed",
                request_id=request_id,
                error=str(exc),
            )
            return {
                "errors": [f"Research planning failed: {exc}"],
                "execution_status": "failed",
            }

        bounded_queries = plan.search_queries[:max_search_queries]
        validated_plan = plan.model_copy(
            update={
                "original_request": user_query,
                "search_queries": bounded_queries,
            }
        )

        return {
            "research_plan": validated_plan,
            "search_queries": bounded_queries,
            "execution_status": "planned",
        }

    return plan_research
