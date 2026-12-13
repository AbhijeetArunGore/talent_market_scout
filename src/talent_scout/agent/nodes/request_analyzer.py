"""LangGraph node for interpreting and validating the user's research request."""

from collections.abc import Callable, Coroutine
from typing import Any

from talent_scout.agent.llm.base import BaseLLMClient, LLMError
from talent_scout.agent.prompts import REQUEST_ANALYSIS_SYSTEM_PROMPT
from talent_scout.agent.schemas import RequestAnalysis
from talent_scout.agent.state import AgentState
from talent_scout.observability.logging import get_logger

logger = get_logger(__name__)


def make_analyze_request_node(
    llm: BaseLLMClient,
) -> Callable[[AgentState], Coroutine[Any, Any, dict[str, Any]]]:
    """Create the request analysis node bound to an LLM client."""

    async def analyze_request(state: AgentState) -> dict[str, Any]:
        user_query = (state.get("user_query") or "").strip()
        request_id = state.get("request_id", "unknown")

        if len(user_query) < 3:
            return {
                "request_analysis": RequestAnalysis(
                    is_valid=False,
                    rejection_reason="Research query is empty or too short.",
                ),
                "errors": ["Research query is empty or too short."],
                "execution_status": "request_rejected",
            }

        try:
            analysis = await llm.generate_structured(
                system_prompt=REQUEST_ANALYSIS_SYSTEM_PROMPT,
                user_prompt=f"User research request:\n{user_query}",
                response_schema=RequestAnalysis,
            )
        except (LLMError, ValueError) as exc:
            logger.warning(
                "request_analysis_failed",
                request_id=request_id,
                error=str(exc),
            )
            return {
                "errors": [f"Request analysis failed: {exc}"],
                "execution_status": "failed",
            }

        if not analysis.is_valid or not analysis.target_roles:
            reason = (
                analysis.rejection_reason
                or "Request could not be mapped to a valid talent market role."
            )
            return {
                "request_analysis": analysis,
                "errors": [reason],
                "execution_status": "request_rejected",
            }

        return {
            "request_analysis": analysis,
            "execution_status": "initialized",
        }

    return analyze_request
