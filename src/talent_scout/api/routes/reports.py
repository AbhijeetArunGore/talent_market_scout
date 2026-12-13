"""FastAPI v1 endpoints for retrieving and exporting persisted MarketBrief reports."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError

from talent_scout.api.dependencies import (
    get_app_settings,
    get_client_id,
    get_db_manager,
    get_metrics,
    get_redis_manager,
)
from talent_scout.api.schemas.research import ReportApiResponse
from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError
from talent_scout.observability.metrics import OperationalMetrics
from talent_scout.persistence.database import DatabaseManager
from talent_scout.persistence.redis_client import RedisManager
from talent_scout.persistence.repositories import (
    MarketReportRepository,
    ResearchRunRepository,
)
from talent_scout.reporting.renderer import (
    export_market_brief_json,
    render_market_brief_markdown,
)
from talent_scout.reporting.schemas import MarketBrief
from talent_scout.services.research import validate_thread_id

router = APIRouter(prefix="/api/v1/research", tags=["Reports"])

SettingsDep = Annotated[Settings, Depends(get_app_settings)]
DbDep = Annotated[DatabaseManager, Depends(get_db_manager)]
RedisDep = Annotated[RedisManager, Depends(get_redis_manager)]
MetricsDep = Annotated[OperationalMetrics, Depends(get_metrics)]
ClientIdDep = Annotated[str, Depends(get_client_id)]


async def _load_persisted_brief(
    *,
    thread_id: str,
    settings: Settings,
    db: DatabaseManager,
    redis_mgr: RedisManager,
    metrics: MetricsDep,
    client_id: str,
) -> MarketBrief:
    await redis_mgr.check_rate_limit(
        scope="get_report",
        client_id=client_id,
        limit_per_minute=settings.rate_limit_report_per_minute,
    )
    clean_id = validate_thread_id(thread_id)
    cache_key = f"tms:cache:brief:{clean_id}"

    cached_json = await redis_mgr.get_cached_json(cache_key)
    if cached_json is not None:
        return MarketBrief.model_validate_json(cached_json)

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
            report_model = await report_repo.get_by_thread_id(clean_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        metrics.db_failures_total += 1
        raise ExternalServiceError(
            "Unable to load report from database.",
            details={"error_type": type(exc).__name__},
        ) from exc

    if report_model is None:
        if run.lifecycle_status == "no_jobs_found":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Insufficient evidence: no matching job postings were found.",
            )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Report is not available; current status is '{run.lifecycle_status}'.",
        )

    brief = MarketBrief.model_validate(report_model.market_brief_json)
    await redis_mgr.set_cached_json(cache_key, brief.model_dump_json())
    return brief


@router.get(
    "/{thread_id}/report",
    response_model=ReportApiResponse,
    summary="Retrieve the persisted MarketBrief for a completed research thread",
)
async def get_report(
    thread_id: str,
    settings: SettingsDep,
    db: DbDep,
    redis_mgr: RedisDep,
    metrics: MetricsDep,
    client_id: ClientIdDep,
) -> ReportApiResponse:
    """Return the validated MarketBrief JSON payload."""
    brief = await _load_persisted_brief(
        thread_id=thread_id,
        settings=settings,
        db=db,
        redis_mgr=redis_mgr,
        metrics=metrics,
        client_id=client_id,
    )
    return ReportApiResponse(
        thread_id=validate_thread_id(thread_id),
        report_status=brief.metadata.report_status,
        market_brief=brief,
        metadata={
            "schema_version": brief.metadata.schema_version,
            "report_id": brief.metadata.report_id,
        },
    )


@router.get(
    "/{thread_id}/report/markdown",
    summary="Download the deterministic Markdown MarketBrief",
)
async def download_report_markdown(
    thread_id: str,
    settings: SettingsDep,
    db: DbDep,
    redis_mgr: RedisDep,
    metrics: MetricsDep,
    client_id: ClientIdDep,
) -> Response:
    """Return the deterministic Markdown report with attachment headers."""
    brief = await _load_persisted_brief(
        thread_id=thread_id,
        settings=settings,
        db=db,
        redis_mgr=redis_mgr,
        metrics=metrics,
        client_id=client_id,
    )
    clean_id = validate_thread_id(thread_id)
    content = render_market_brief_markdown(brief)
    filename = f"market_brief_{clean_id}.md"
    return Response(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    "/{thread_id}/report/json",
    summary="Download the validated JSON MarketBrief",
)
async def download_report_json(
    thread_id: str,
    settings: SettingsDep,
    db: DbDep,
    redis_mgr: RedisDep,
    metrics: MetricsDep,
    client_id: ClientIdDep,
) -> Response:
    """Return the validated JSON MarketBrief with attachment headers."""
    brief = await _load_persisted_brief(
        thread_id=thread_id,
        settings=settings,
        db=db,
        redis_mgr=redis_mgr,
        metrics=metrics,
        client_id=client_id,
    )
    clean_id = validate_thread_id(thread_id)
    content = export_market_brief_json(brief)
    filename = f"market_brief_{clean_id}.json"
    return Response(
        content=content,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
