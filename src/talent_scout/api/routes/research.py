"""FastAPI v1 endpoints for creating, listing, tracking, and approving research runs."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError

from talent_scout.agent.llm.base import BaseLLMClient
from talent_scout.agent.schemas import ApprovalRequest
from talent_scout.api.dependencies import (
    RunTracker,
    get_app_settings,
    get_client_id,
    get_db_manager,
    get_job_provider,
    get_llm_client,
    get_metrics,
    get_redis_manager,
    get_run_tracker,
)
from talent_scout.api.schemas.research import (
    ApprovalActionRequest,
    ApprovalActionResponse,
    CreateResearchRequest,
    CreateResearchResponse,
    ResearchHistoryItem,
    ResearchHistoryResponse,
    ResearchStatusApiResponse,
)
from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError
from talent_scout.observability.logging import get_logger
from talent_scout.observability.metrics import OperationalMetrics
from talent_scout.persistence.database import DatabaseManager
from talent_scout.persistence.redis_client import RedisManager
from talent_scout.persistence.repositories import (
    ExecutionRepository,
    MarketReportRepository,
    ResearchRunRepository,
)
from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.services.research import (
    resume_market_research,
    start_market_research,
    validate_thread_id,
)
from talent_scout.worker import ResearchWorker

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/research", tags=["Research"])

SettingsDep = Annotated[Settings, Depends(get_app_settings)]
ProviderDep = Annotated[BaseJobProvider, Depends(get_job_provider)]
LLMDep = Annotated[BaseLLMClient, Depends(get_llm_client)]
TrackerDep = Annotated[RunTracker, Depends(get_run_tracker)]
DbDep = Annotated[DatabaseManager, Depends(get_db_manager)]
RedisDep = Annotated[RedisManager, Depends(get_redis_manager)]
MetricsDep = Annotated[OperationalMetrics, Depends(get_metrics)]
ClientIdDep = Annotated[str, Depends(get_client_id)]


@router.get(
    "",
    response_model=ResearchHistoryResponse,
    summary="List paginated research runs from persistent storage",
)
async def list_research_runs(
    db: DbDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
) -> ResearchHistoryResponse:
    """Return paginated research run summaries ordered newest-first."""
    try:
        async with db.session_factory() as session:
            repo = ResearchRunRepository(session)
            runs, total = await repo.list_runs(
                limit=limit, offset=offset, status_filter=status_filter
            )
    except SQLAlchemyError as exc:
        raise ExternalServiceError(
            "Unable to query research history from database.",
            details={"error_type": type(exc).__name__},
        ) from exc

    return ResearchHistoryResponse(
        items=[
            ResearchHistoryItem(
                thread_id=r.thread_id,
                lifecycle_status=r.lifecycle_status,
                current_stage=r.current_stage,
                approval_status=r.approval_status,
                execution_attempt=r.execution_attempt,
                created_at=r.created_at,
                updated_at=r.updated_at,
            )
            for r in runs
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=CreateResearchResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new talent market research thread",
)
async def create_research(
    payload: CreateResearchRequest,
    settings: SettingsDep,
    provider: ProviderDep,
    llm: LLMDep,
    db: DbDep,
    redis_mgr: RedisDep,
    metrics: MetricsDep,
    client_id: ClientIdDep,
) -> CreateResearchResponse:
    """Create a research thread, plan queries, persist run, and pause at HITL gate."""
    await redis_mgr.check_rate_limit(
        scope="create_research",
        client_id=client_id,
        limit_per_minute=settings.rate_limit_create_per_minute,
    )

    query_text = payload.to_natural_language_query()
    result = await start_market_research(
        query_text,
        provider=provider,
        llm=llm,
        settings=settings,
    )

    if result.execution_status == "failed":
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=result.errors[0] if result.errors else "Failed to plan research.",
        )

    stage = (
        "Request rejected"
        if result.execution_status == "request_rejected"
        else "Waiting for human approval"
    )
    try:
        async with db.session_factory() as session:
            repo = ResearchRunRepository(session)
            run = await repo.create_run(
                thread_id=result.thread_id,
                request_payload=payload.model_dump(mode="json"),
                lifecycle_status=result.execution_status,
                current_stage=stage,
                approval_status=result.approval_status,
                approval_request=(
                    result.approval_request.model_dump(mode="json")
                    if result.approval_request is not None
                    else None
                ),
                warnings=result.warnings,
            )
            await repo.record_audit_event(
                thread_id=result.thread_id,
                event_type="research_created",
                actor="api",
                details={"lifecycle_status": result.execution_status},
            )
            await session.commit()
            created_at = run.created_at
    except SQLAlchemyError as exc:
        metrics.db_failures_total += 1
        raise ExternalServiceError(
            "Failed to persist research run.",
            details={"error_type": type(exc).__name__},
        ) from exc

    if result.execution_status == "request_rejected":
        return CreateResearchResponse(
            thread_id=result.thread_id,
            status="request_rejected",
            created_at=created_at,
            next_required_action="none",
            message=result.errors[0] if result.errors else "Research request was rejected.",
        )

    return CreateResearchResponse(
        thread_id=result.thread_id,
        status=result.execution_status,
        created_at=created_at,
        next_required_action=(
            "approve_plan" if result.execution_status == "awaiting_approval" else "none"
        ),
        approval_request=result.approval_request,
        message=(
            "Research plan prepared and awaiting human approval before external job retrieval."
            if result.execution_status == "awaiting_approval"
            else "Research initialized."
        ),
    )


@router.get(
    "/{thread_id}",
    response_model=ResearchStatusApiResponse,
    summary="Get durable status for a research thread",
)
async def get_research_status(
    thread_id: str,
    db: DbDep,
    metrics: MetricsDep,
) -> ResearchStatusApiResponse:
    """Read authoritative workflow status from persistent storage."""
    clean_id = validate_thread_id(thread_id)
    try:
        async with db.session_factory() as session:
            run_repo = ResearchRunRepository(session)
            report_repo = MarketReportRepository(session)
            run = await run_repo.get_by_thread_id(clean_id)
            if run is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Research thread '{clean_id}' was not found.",
                )
            report = await report_repo.get_by_thread_id(clean_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        metrics.db_failures_total += 1
        raise ExternalServiceError(
            "Unable to fetch research status from database.",
            details={"error_type": type(exc).__name__},
        ) from exc

    approval_req = (
        ApprovalRequest.model_validate(run.approval_request)
        if run.approval_request is not None and run.lifecycle_status == "awaiting_approval"
        else None
    )
    # Map 'queued' to 'running' for client polling compatibility
    exposed_status = "running" if run.lifecycle_status == "queued" else run.lifecycle_status

    return ResearchStatusApiResponse(
        thread_id=clean_id,
        workflow_status=exposed_status,
        current_stage=run.current_stage,
        approval_required=(run.lifecycle_status == "awaiting_approval"),
        approval_status=run.approval_status,  # type: ignore[arg-type]
        approval_request=approval_req,
        has_report=(report is not None),
        created_at=run.created_at,
        updated_at=run.updated_at,
        warnings=list(run.warnings or []),
        safe_error=run.safe_failure_message,
    )


@router.post(
    "/{thread_id}/approve",
    response_model=ApprovalActionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Approve, edit-and-approve, or reject a pending research plan",
)
async def approve_research_plan(
    thread_id: str,
    payload: ApprovalActionRequest,
    settings: SettingsDep,
    provider: ProviderDep,
    llm: LLMDep,
    tracker: TrackerDep,
    db: DbDep,
    redis_mgr: RedisDep,
    metrics: MetricsDep,
    client_id: ClientIdDep,
) -> ApprovalActionResponse:
    """Persist human decision, enqueue durable execution, and trigger worker if embedded."""
    await redis_mgr.check_rate_limit(
        scope="approve_research",
        client_id=client_id,
        limit_per_minute=settings.rate_limit_approve_per_minute,
    )
    clean_id = validate_thread_id(thread_id)

    if payload.decision == "edit_and_approve" and payload.edits is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="edit_and_approve requires an 'edits' payload.",
        )

    decision_dict = payload.model_dump(exclude_none=True)

    try:
        async with db.session_factory() as session:
            run_repo = ResearchRunRepository(session)
            exec_repo = ExecutionRepository(session, is_sqlite=db.is_sqlite)
            run = await run_repo.get_by_thread_id(clean_id)
            if run is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Research thread '{clean_id}' was not found.",
                )
            if run.lifecycle_status != "awaiting_approval":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Thread '{clean_id}' is in state '{run.lifecycle_status}' "
                        "and is not awaiting approval."
                    ),
                )

            if payload.decision == "reject":
                res = await resume_market_research(
                    clean_id,
                    decision_dict,
                    provider=provider,
                    llm=llm,
                    settings=settings,
                )
                await run_repo.update_lifecycle(
                    clean_id,
                    lifecycle_status=res.execution_status,
                    current_stage="Plan rejected",
                    approval_status="rejected",
                )
                await run_repo.record_audit_event(
                    thread_id=clean_id,
                    event_type="plan_rejected",
                    actor="human",
                    details={"reason": payload.reason or ""},
                )
                await session.commit()
                return ApprovalActionResponse(
                    thread_id=clean_id,
                    status=res.execution_status,
                    approval_status="rejected",
                    message=(
                        "Research plan rejected; workflow terminated without external retrieval."
                    ),
                    next_required_action="none",
                )

            _, created_exec = await exec_repo.enqueue_execution(
                thread_id=clean_id,
                decision_payload=decision_dict,
                max_attempts=settings.worker_max_attempts,
            )
            if not created_exec:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An execution is already queued or running for this thread.",
                )

            event_type = (
                "plan_edited" if payload.decision == "edit_and_approve" else "plan_approved"
            )
            await run_repo.update_lifecycle(
                clean_id,
                lifecycle_status="queued",
                current_stage="Queued for durable worker execution",
                approval_status="approved",
            )
            await run_repo.record_audit_event(
                thread_id=clean_id,
                event_type=event_type,
                actor="human",
                details={"decision": payload.decision},
            )
            await session.commit()
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        metrics.db_failures_total += 1
        raise ExternalServiceError(
            "Failed to enqueue durable execution.",
            details={"error_type": type(exc).__name__},
        ) from exc

    await redis_mgr.invalidate_key(f"tms:cache:brief:{clean_id}")

    if settings.worker_embedded_in_api:
        worker = ResearchWorker(
            db=db,
            settings=settings,
            provider=provider,
            llm=llm,
            worker_id=f"embedded-{clean_id[:8]}",
        )
        tracker.tasks[clean_id] = asyncio.create_task(worker.process_one())

    return ApprovalActionResponse(
        thread_id=clean_id,
        status="running",
        approval_status="approved",
        message="Research plan accepted and queued for durable execution.",
        next_required_action="poll_status",
    )
