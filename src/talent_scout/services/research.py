"""Service-level HITL execution, resumption, status, and result retrieval."""

import asyncio
import re
from contextlib import nullcontext
from typing import Any, Literal, cast
from uuid import uuid4

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.types import Command
from pydantic import BaseModel, Field

from talent_scout.agent.graph import build_market_scout_graph
from talent_scout.agent.llm.base import BaseLLMClient
from talent_scout.agent.schemas import (
    ApprovalRequest,
    ApprovalStatus,
    MarketReport,
)
from talent_scout.agent.state import AgentState, ExecutionStatus
from talent_scout.config.settings import Settings, get_settings
from talent_scout.exceptions import ValidationError
from talent_scout.observability.logging import get_logger
from talent_scout.persistence.checkpointer import open_checkpointer
from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.reporting.renderer import (
    export_market_brief_json,
    render_market_brief_markdown,
)
from talent_scout.reporting.schemas import MarketBrief

logger = get_logger(__name__)

_THREAD_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{3,128}$")


class ResearchExecutionResult(BaseModel):
    """Result returned by start_market_research and resume_market_research."""

    thread_id: str
    request_id: str
    execution_status: ExecutionStatus | Literal["not_found"]
    approval_status: ApprovalStatus | None = None
    approval_request: ApprovalRequest | None = None
    report: MarketReport | None = None
    market_brief: MarketBrief | None = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ResearchStatusResult(BaseModel):
    """Non-mutating status snapshot read from a persisted checkpoint."""

    thread_id: str
    found: bool
    execution_status: ExecutionStatus | Literal["not_found"]
    approval_status: ApprovalStatus | None = None
    has_report: bool = False
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class ResearchReportResult(BaseModel):
    """Report retrieval response."""

    thread_id: str
    available: bool
    execution_status: ExecutionStatus | Literal["not_found"]
    report: MarketReport | None = None
    market_brief: MarketBrief | None = None
    markdown: str | None = None
    json_export: str | None = None
    message: str


def validate_thread_id(thread_id: str) -> str:
    """Validate thread_id format before checkpoint lookup."""
    cleaned = thread_id.strip()
    if not _THREAD_ID_RE.match(cleaned):
        raise ValidationError(
            "Invalid thread_id format. Must be 3-128 alphanumeric, '-', or '_' characters."
        )
    return cleaned


def _extract_interrupt_approval_request(raw_state: dict[str, Any]) -> ApprovalRequest | None:
    """Extract ApprovalRequest from LangGraph __interrupt__ payload or state."""
    interrupts = raw_state.get("__interrupt__")
    if isinstance(interrupts, (list, tuple)) and interrupts:
        first = interrupts[0]
        value = getattr(first, "value", first)
        if isinstance(value, dict):
            try:
                return ApprovalRequest.model_validate(value)
            except Exception:
                pass
    existing = raw_state.get("approval_request")
    if existing is not None:
        return ApprovalRequest.model_validate(existing)
    return None


def _build_execution_result(
    raw_state: dict[str, Any], *, thread_id: str
) -> ResearchExecutionResult:
    request_id = str(raw_state.get("request_id") or thread_id)
    has_interrupt = bool(raw_state.get("__interrupt__"))
    exec_status = cast(
        ExecutionStatus,
        "awaiting_approval"
        if has_interrupt
        else (raw_state.get("execution_status") or "initialized"),
    )
    approval_request = _extract_interrupt_approval_request(raw_state) if has_interrupt else None
    raw_report = raw_state.get("report")
    report = MarketReport.model_validate(raw_report) if raw_report is not None else None
    raw_brief = raw_state.get("market_brief")
    market_brief = MarketBrief.model_validate(raw_brief) if raw_brief is not None else None

    return ResearchExecutionResult(
        thread_id=thread_id,
        request_id=request_id,
        execution_status=exec_status,
        approval_status=raw_state.get("approval_status"),
        approval_request=approval_request,
        report=report,
        market_brief=market_brief,
        warnings=list(raw_state.get("warnings") or []),
        errors=list(raw_state.get("errors") or []),
    )


async def start_market_research(
    query: str,
    *,
    provider: BaseJobProvider,
    llm: BaseLLMClient,
    settings: Settings | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
    thread_id: str | None = None,
    request_id: str | None = None,
) -> ResearchExecutionResult:
    """Start a human-approved market research run and pause before job retrieval."""
    resolved = settings or get_settings()
    resolved_thread_id = validate_thread_id(thread_id) if thread_id else str(uuid4())
    resolved_request_id = request_id or resolved_thread_id

    initial_state: AgentState = {
        "thread_id": resolved_thread_id,
        "request_id": resolved_request_id,
        "user_query": query,
        "warnings": [],
        "errors": [],
        "execution_status": "initialized",
    }
    config: dict[str, Any] = {
        "configurable": {"thread_id": resolved_thread_id},
        "recursion_limit": resolved.agent_max_iterations,
    }

    cm = nullcontext(checkpointer) if checkpointer is not None else open_checkpointer(resolved)
    async with cm as saver:
        graph = build_market_scout_graph(
            provider=provider,
            llm=llm,
            settings=resolved,
            require_approval=True,
            checkpointer=saver,
        )
        logger.info(
            "hitl_research_started",
            thread_id=resolved_thread_id,
            request_id=resolved_request_id,
        )
        try:
            raw_state = await asyncio.wait_for(
                graph.ainvoke(initial_state, config=cast(Any, config)),
                timeout=resolved.agent_execution_timeout,
            )
        except TimeoutError:
            return ResearchExecutionResult(
                thread_id=resolved_thread_id,
                request_id=resolved_request_id,
                execution_status="failed",
                errors=[f"Research start timed out after {resolved.agent_execution_timeout}s."],
            )

    return _build_execution_result(dict(raw_state), thread_id=resolved_thread_id)


async def resume_market_research(
    thread_id: str,
    decision: dict[str, Any],
    *,
    provider: BaseJobProvider,
    llm: BaseLLMClient,
    settings: Settings | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> ResearchExecutionResult:
    """Resume an interrupted market research execution on the same thread_id."""
    resolved = settings or get_settings()
    clean_thread_id = validate_thread_id(thread_id)
    config: dict[str, Any] = {
        "configurable": {"thread_id": clean_thread_id},
        "recursion_limit": resolved.agent_max_iterations,
    }

    cm = nullcontext(checkpointer) if checkpointer is not None else open_checkpointer(resolved)
    async with cm as saver:
        graph = build_market_scout_graph(
            provider=provider,
            llm=llm,
            settings=resolved,
            require_approval=True,
            checkpointer=saver,
        )
        snapshot = await graph.aget_state(cast(Any, config))
        if not snapshot.values:
            raise ValidationError(f"No checkpoint found for thread_id '{clean_thread_id}'.")

        # Prevent duplicate retrieval/execution if already finalized (not interrupted)
        if not snapshot.next:
            existing = dict(snapshot.values)
            warnings = list(existing.get("warnings") or [])
            warnings.append("Execution is already finalized; duplicate resume was ignored.")
            existing["warnings"] = warnings
            return _build_execution_result(existing, thread_id=clean_thread_id)

        logger.info("hitl_research_resuming", thread_id=clean_thread_id)
        try:
            raw_state = await asyncio.wait_for(
                graph.ainvoke(Command(resume=decision), config=cast(Any, config)),
                timeout=resolved.agent_execution_timeout,
            )
        except TimeoutError:
            return ResearchExecutionResult(
                thread_id=clean_thread_id,
                request_id=str(snapshot.values.get("request_id") or clean_thread_id),
                execution_status="failed",
                errors=[f"Research resume timed out after {resolved.agent_execution_timeout}s."],
            )

    return _build_execution_result(dict(raw_state), thread_id=clean_thread_id)


async def get_market_research_status(
    thread_id: str,
    *,
    provider: BaseJobProvider,
    llm: BaseLLMClient,
    settings: Settings | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> ResearchStatusResult:
    """Read checkpoint status without mutating execution state."""
    resolved = settings or get_settings()
    clean_thread_id = validate_thread_id(thread_id)
    config: dict[str, Any] = {"configurable": {"thread_id": clean_thread_id}}

    cm = nullcontext(checkpointer) if checkpointer is not None else open_checkpointer(resolved)
    async with cm as saver:
        graph = build_market_scout_graph(
            provider=provider,
            llm=llm,
            settings=resolved,
            require_approval=True,
            checkpointer=saver,
        )
        snapshot = await graph.aget_state(cast(Any, config))

    if not snapshot.values:
        return ResearchStatusResult(
            thread_id=clean_thread_id,
            found=False,
            execution_status="not_found",
        )

    values = dict(snapshot.values)
    is_interrupted = bool(snapshot.next)
    exec_status = cast(
        ExecutionStatus,
        "awaiting_approval"
        if is_interrupted
        else (values.get("execution_status") or "initialized"),
    )

    return ResearchStatusResult(
        thread_id=clean_thread_id,
        found=True,
        execution_status=exec_status,
        approval_status=values.get("approval_status"),
        has_report=values.get("report") is not None,
        warnings=list(values.get("warnings") or []),
        errors=list(values.get("errors") or []),
    )


async def get_market_research_result(
    thread_id: str,
    *,
    provider: BaseJobProvider,
    llm: BaseLLMClient,
    settings: Settings | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> ResearchReportResult:
    """Retrieve the validated MarketReport if completed, or return current status."""
    resolved = settings or get_settings()
    clean_thread_id = validate_thread_id(thread_id)
    config: dict[str, Any] = {"configurable": {"thread_id": clean_thread_id}}

    cm = nullcontext(checkpointer) if checkpointer is not None else open_checkpointer(resolved)
    async with cm as saver:
        graph = build_market_scout_graph(
            provider=provider,
            llm=llm,
            settings=resolved,
            require_approval=True,
            checkpointer=saver,
        )
        snapshot = await graph.aget_state(cast(Any, config))

    if not snapshot.values:
        return ResearchReportResult(
            thread_id=clean_thread_id,
            available=False,
            execution_status="not_found",
            message=f"No execution found for thread_id '{clean_thread_id}'.",
        )

    values = dict(snapshot.values)
    is_interrupted = bool(snapshot.next)
    exec_status = cast(
        ExecutionStatus,
        "awaiting_approval"
        if is_interrupted
        else (values.get("execution_status") or "initialized"),
    )
    raw_report = values.get("report")
    raw_brief = values.get("market_brief")
    if raw_report is not None and exec_status == "completed":
        validated_brief = MarketBrief.model_validate(raw_brief) if raw_brief is not None else None
        return ResearchReportResult(
            thread_id=clean_thread_id,
            available=True,
            execution_status=exec_status,
            report=MarketReport.model_validate(raw_report),
            market_brief=validated_brief,
            markdown=(
                render_market_brief_markdown(validated_brief)
                if validated_brief is not None
                else None
            ),
            json_export=(
                export_market_brief_json(validated_brief) if validated_brief is not None else None
            ),
            message="Market report is available.",
        )

    return ResearchReportResult(
        thread_id=clean_thread_id,
        available=False,
        execution_status=exec_status,
        message=f"Report is not available; current status is '{exec_status}'.",
    )
