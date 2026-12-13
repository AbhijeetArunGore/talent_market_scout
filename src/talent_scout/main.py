"""FastAPI application entrypoint."""

import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import uuid4

import structlog
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from talent_scout.api.dependencies import RunTracker
from talent_scout.api.routes.health import router as health_router
from talent_scout.api.routes.reports import router as reports_router
from talent_scout.api.routes.research import router as research_router
from talent_scout.api.schemas.common import ApiErrorResponse
from talent_scout.config.settings import Settings, get_settings
from talent_scout.exceptions import TalentScoutError
from talent_scout.observability.logging import configure_logging, get_logger
from talent_scout.observability.metrics import OperationalMetrics
from talent_scout.persistence.database import DatabaseManager
from talent_scout.persistence.redis_client import RedisManager

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize logging, DB pool, Redis pool, and clean shutdown lifecycle."""
    settings: Settings = app.state.settings
    configure_logging(log_level=settings.log_level, app_env=settings.app_env)
    logger.info(
        "application_starting",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )
    yield
    tracker: RunTracker | None = getattr(app.state, "run_tracker", None)
    if tracker is not None:
        await tracker.shutdown()
    db_mgr: DatabaseManager | None = getattr(app.state, "db_manager", None)
    if db_mgr is not None:
        await db_mgr.dispose()
    redis_mgr: RedisManager | None = getattr(app.state, "redis_manager", None)
    if redis_mgr is not None:
        await redis_mgr.close()
    logger.info("application_stopping", app_name=settings.app_name)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_settings()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description=(
            "Evidence-backed AI talent market intelligence platform. "
            "Modular monolith backend with durable persistence, HITL approval, "
            "and MarketBrief reporting."
        ),
        debug=resolved_settings.debug,
        lifespan=lifespan,
    )
    metrics = OperationalMetrics()
    app.state.settings = resolved_settings
    app.state.metrics = metrics
    app.state.run_tracker = RunTracker()
    app.state.db_manager = DatabaseManager(resolved_settings)
    app.state.redis_manager = RedisManager(resolved_settings, metrics=metrics)
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: resolved_settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.api_allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-Correlation-ID"],
    )

    @app.middleware("http")
    async def request_guard_and_correlation_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid4())
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            correlation_id=correlation_id,
            method=request.method,
            path=request.url.path,
        )
        t0 = time.perf_counter()
        try:
            content_length = request.headers.get("content-length")
            if (
                content_length
                and content_length.isdigit()
                and int(content_length) > resolved_settings.api_max_request_bytes
            ):
                err = ApiErrorResponse(
                    code="payload_too_large",
                    message="Request body exceeds maximum allowed size.",
                    correlation_id=correlation_id,
                )
                return JSONResponse(status_code=413, content=err.model_dump())

            response = await call_next(request)
            response.headers["X-Correlation-ID"] = correlation_id
            metrics.api_requests_total += 1
            if response.status_code >= 500:
                metrics.api_errors_total += 1
            metrics.api_latency_ms_sum += (time.perf_counter() - t0) * 1000.0
            return response
        finally:
            structlog.contextvars.clear_contextvars()

    @app.exception_handler(TalentScoutError)
    async def domain_error_handler(_request: Request, exc: TalentScoutError) -> JSONResponse:
        context = structlog.contextvars.get_contextvars()
        correlation_id = context.get("correlation_id")
        logger.warning(
            "domain_error",
            code=exc.code,
            status_code=exc.status_code,
            message=exc.message,
        )
        payload = ApiErrorResponse(
            code=exc.code,
            message=exc.message,
            details=exc.details,
            correlation_id=str(correlation_id) if correlation_id else None,
            retryable=exc.status_code in {429, 502, 503, 504},
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        context = structlog.contextvars.get_contextvars()
        correlation_id = context.get("correlation_id")
        field_errors = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "message": str(err.get("msg", "Invalid value")),
            }
            for err in exc.errors()
        ]
        payload = ApiErrorResponse(
            code="request_validation_error",
            message="One or more request fields failed validation.",
            correlation_id=str(correlation_id) if correlation_id else None,
            field_errors=field_errors,
            retryable=False,
        )
        return JSONResponse(status_code=422, content=payload.model_dump())

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
        context = structlog.contextvars.get_contextvars()
        correlation_id = context.get("correlation_id")
        payload = ApiErrorResponse(
            code=f"http_{exc.status_code}",
            message=str(exc.detail),
            correlation_id=str(correlation_id) if correlation_id else None,
            retryable=exc.status_code in {429, 503, 504},
        )
        return JSONResponse(status_code=exc.status_code, content=payload.model_dump())

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
        context = structlog.contextvars.get_contextvars()
        correlation_id = context.get("correlation_id")
        logger.exception("unhandled_error", error_type=type(exc).__name__)
        payload = ApiErrorResponse(
            code="internal_error",
            message="An unexpected internal error occurred.",
            correlation_id=str(correlation_id) if correlation_id else None,
            retryable=False,
        )
        return JSONResponse(status_code=500, content=payload.model_dump())

    app.include_router(health_router)
    app.include_router(research_router)
    app.include_router(reports_router)
    return app


app = create_app()
