"""Human-in-the-loop plan validation and approval interrupt nodes."""

from collections.abc import Callable
from typing import Any

from langgraph.types import interrupt
from pydantic import ValidationError

from talent_scout.agent.schemas import (
    ApprovalDecision,
    ApprovalRequest,
    ResearchPlan,
)
from talent_scout.agent.state import AgentState
from talent_scout.observability.logging import get_logger

logger = get_logger(__name__)


def make_validate_plan_node(
    *,
    max_search_queries: int = 3,
    max_jobs: int = 100,
) -> Callable[[AgentState], dict[str, Any]]:
    """Create a node that validates the proposed ResearchPlan and prepares ApprovalRequest."""

    def validate_plan(state: AgentState) -> dict[str, Any]:
        plan = state.get("research_plan")
        analysis = state.get("request_analysis")
        thread_id = state.get("thread_id") or state.get("request_id") or "unknown"
        request_id = state.get("request_id") or thread_id
        warnings = list(state.get("warnings") or [])

        if plan is None:
            return {
                "errors": [*(state.get("errors") or []), "No research plan to validate."],
                "execution_status": "failed",
            }

        try:
            validated_plan = ResearchPlan.model_validate(plan)
        except ValidationError as exc:
            return {
                "errors": [*(state.get("errors") or []), f"Invalid research plan: {exc}"],
                "execution_status": "failed",
            }

        if len(validated_plan.search_queries) > max_search_queries:
            validated_plan = validated_plan.model_copy(
                update={"search_queries": validated_plan.search_queries[:max_search_queries]}
            )
            warnings.append(
                f"Search queries truncated to configured maximum of {max_search_queries}."
            )

        locations: list[str] = []
        if validated_plan.target_geography:
            locations.append(validated_plan.target_geography)
        for q in validated_plan.search_queries:
            if q.location and q.location not in locations:
                locations.append(q.location)

        approval_request = ApprovalRequest(
            thread_id=thread_id,
            request_id=request_id,
            original_request=validated_plan.original_request,
            proposed_target_roles=validated_plan.target_roles,
            target_locations=locations,
            skills_and_technologies=(
                analysis.skills_or_technologies if analysis is not None else []
            ),
            experience_level=validated_plan.experience_level,
            employment_type=validated_plan.employment_type,
            search_queries=validated_plan.search_queries,
            max_job_retrieval_limit=max_jobs,
            expected_analysis_dimensions=validated_plan.requested_dimensions,
            warnings=warnings,
            instructions=(
                "Review the proposed research plan and search queries. "
                "Respond with decision='approve', 'edit_and_approve' (with edits), or 'reject'."
            ),
        )

        return {
            "research_plan": validated_plan,
            "search_queries": validated_plan.search_queries,
            "approval_status": "pending",
            "approval_request": approval_request,
            "warnings": warnings,
            "execution_status": "awaiting_approval",
        }

    return validate_plan


def make_human_approval_node(
    *,
    max_search_queries: int = 3,
    max_jobs: int = 100,
) -> Callable[[AgentState], dict[str, Any]]:
    """Create the LangGraph interrupt() node for human plan approval."""

    def human_approval(state: AgentState) -> dict[str, Any]:
        approval_request = state.get("approval_request")
        plan = state.get("research_plan")
        thread_id = state.get("thread_id") or state.get("request_id") or "unknown"
        warnings = list(state.get("warnings") or [])

        if approval_request is None or plan is None:
            return {
                "errors": [
                    *(state.get("errors") or []),
                    "Approval gate reached without a validated research plan.",
                ],
                "execution_status": "failed",
            }

        payload = approval_request.model_dump(mode="json")
        if state.get("approval_status") == "revision_required" and state.get("approval_reason"):
            payload["validation_error"] = state.get("approval_reason")

        human_response = interrupt(payload)

        try:
            decision = ApprovalDecision.model_validate(human_response)
        except ValidationError as exc:
            logger.warning(
                "invalid_approval_payload",
                thread_id=thread_id,
                error_count=exc.error_count(),
            )
            reason = (
                "Invalid approval decision payload. Supply approve, edit_and_approve, or reject."
            )
            return {
                "approval_status": "revision_required",
                "approval_reason": reason,
                "warnings": [*warnings, reason],
                "execution_status": "awaiting_approval",
            }

        if decision.decision == "reject":
            logger.info("research_plan_rejected", thread_id=thread_id)
            return {
                "approval_status": "rejected",
                "approval_decision": "reject",
                "approval_reason": decision.reason or "Rejected by human reviewer.",
                "execution_status": "rejected",
            }

        if decision.decision == "approve":
            logger.info("research_plan_approved", thread_id=thread_id)
            return {
                "approval_status": "approved",
                "approval_decision": "approve",
                "approval_reason": decision.reason,
                "approved_plan": plan,
                "search_queries": plan.search_queries,
                "execution_status": "approved",
            }

        # decision.decision == "edit_and_approve"
        if decision.edits is None:
            reason = "edit_and_approve requires an edits object."
            return {
                "approval_status": "revision_required",
                "approval_reason": reason,
                "warnings": [*warnings, reason],
                "execution_status": "awaiting_approval",
            }

        edits_data = decision.edits.model_dump(exclude_none=True)
        max_jobs_override = edits_data.pop("max_jobs", None)
        if max_jobs_override is not None and max_jobs_override > max_jobs:
            reason = f"Edited max_jobs ({max_jobs_override}) exceeds limit ({max_jobs})."
            return {
                "approval_status": "revision_required",
                "approval_reason": reason,
                "warnings": [*warnings, reason],
                "execution_status": "awaiting_approval",
            }

        merged_dict = plan.model_dump()
        merged_dict.update(edits_data)

        try:
            edited_plan = ResearchPlan.model_validate(merged_dict)
        except ValidationError as exc:
            reason = f"Edited research plan failed validation: {exc}"
            return {
                "approval_status": "revision_required",
                "approval_reason": reason,
                "warnings": [*warnings, reason],
                "execution_status": "awaiting_approval",
            }

        if len(edited_plan.search_queries) > max_search_queries:
            reason = (
                f"Edited search_queries count ({len(edited_plan.search_queries)}) "
                f"exceeds limit ({max_search_queries})."
            )
            return {
                "approval_status": "revision_required",
                "approval_reason": reason,
                "warnings": [*warnings, reason],
                "execution_status": "awaiting_approval",
            }

        logger.info("research_plan_edited_and_approved", thread_id=thread_id)
        return {
            "approval_status": "approved",
            "approval_decision": "edit_and_approve",
            "approval_reason": decision.reason,
            "approved_plan": edited_plan,
            "search_queries": edited_plan.search_queries,
            "max_jobs_override": max_jobs_override,
            "execution_status": "approved",
        }

    return human_approval
