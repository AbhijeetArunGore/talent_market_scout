"""Durable background worker claiming and executing approved research runs."""

import asyncio
import contextlib
import signal
from datetime import UTC, datetime
from uuid import uuid4

from talent_scout.agent.llm.base import BaseLLMClient, LLMConnectionError
from talent_scout.agent.llm.factory import create_llm_client
from talent_scout.config.settings import Settings, get_settings
from talent_scout.exceptions import ExternalServiceError, ValidationError
from talent_scout.observability.logging import configure_logging, get_logger
from talent_scout.persistence.database import DatabaseManager
from talent_scout.persistence.repositories import (
    ExecutionRepository,
    MarketReportRepository,
    ResearchRunRepository,
)
from talent_scout.providers.jobs.adzuna import AdzunaJobProvider
from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.providers.jobs.exceptions import (
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from talent_scout.services.research import resume_market_research

logger = get_logger(__name__)


def _is_retryable_exception(exc: Exception) -> tuple[bool, str]:
    if isinstance(exc, (ProviderAuthError, ValidationError)):
        return False, getattr(exc, "code", "permanent_error")
    if isinstance(exc, (ProviderRateLimitError, ProviderTimeoutError, LLMConnectionError)):
        return True, getattr(exc, "code", "transient_error")
    if isinstance(exc, ExternalServiceError):
        return True, exc.code
    return False, type(exc).__name__


class ResearchWorker:
    """Claims durable ExecutionRecord items and resumes LangGraph threads."""

    def __init__(
        self,
        *,
        db: DatabaseManager,
        settings: Settings,
        provider: BaseJobProvider,
        llm: BaseLLMClient,
        worker_id: str | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.provider = provider
        self.llm = llm
        self.worker_id = worker_id or f"worker-{uuid4().hex[:8]}"
        self._stop_event = asyncio.Event()

    def request_shutdown(self) -> None:
        """Signal the worker loop to stop after active tasks finish."""
        self._stop_event.set()

    async def process_one(self) -> bool:
        """Claim and process a single eligible execution; returns True if work was claimed."""
        async with self.db.session_factory() as session:
            exec_repo = ExecutionRepository(session, is_sqlite=self.db.is_sqlite)
            run_repo = ResearchRunRepository(session)
            claimed = await exec_repo.claim_next_execution(
                worker_id=self.worker_id,
                lease_seconds=self.settings.worker_lease_seconds,
            )
            if claimed is None:
                await session.rollback()
                return False

            thread_id = claimed.thread_id
            execution_id = claimed.id
            attempt = claimed.attempt_count
            decision_payload = dict(claimed.decision_payload)

            await run_repo.update_lifecycle(
                thread_id,
                lifecycle_status="running",
                current_stage="Retrieving jobs, extracting skills, and generating MarketBrief",
                started_at=datetime.now(UTC),
                execution_attempt=attempt,
            )
            await run_repo.record_audit_event(
                thread_id=thread_id,
                event_type="execution_started",
                actor="worker",
                details={"worker_id": self.worker_id, "attempt": attempt},
            )
            await session.commit()

        logger.info(
            "worker_execution_claimed",
            worker_id=self.worker_id,
            thread_id=thread_id,
            execution_id=execution_id,
            attempt=attempt,
        )

        try:
            result = await resume_market_research(
                thread_id,
                decision_payload,
                provider=self.provider,
                llm=self.llm,
                settings=self.settings,
            )
        except Exception as exc:
            retryable, category = _is_retryable_exception(exc)
            await self._handle_failure(
                execution_id=execution_id,
                thread_id=thread_id,
                error_message=str(exc),
                failure_category=category,
                retryable=retryable,
            )
            return True

        # Persist report BEFORE marking run completed
        async with self.db.session_factory() as session:
            exec_repo = ExecutionRepository(session, is_sqlite=self.db.is_sqlite)
            run_repo = ResearchRunRepository(session)
            report_repo = MarketReportRepository(session)

            if result.market_brief is not None:
                brief = result.market_brief
                await report_repo.upsert_report(
                    thread_id=thread_id,
                    report_id=brief.metadata.report_id,
                    schema_version=brief.metadata.schema_version,
                    report_status=brief.metadata.report_status,
                    market_brief_json=brief.model_dump(mode="json"),
                    generated_at=brief.metadata.generated_at,
                    methodology_version=brief.methodology.confidence_policy_version,
                )

            final_status = result.execution_status
            safe_err = result.errors[0] if result.errors else None
            await run_repo.update_lifecycle(
                thread_id,
                lifecycle_status=final_status,
                current_stage=(
                    "Completed" if final_status == "completed" else f"Finished ({final_status})"
                ),
                completed_at=datetime.now(UTC),
                safe_failure_message=safe_err,
                warnings=result.warnings,
            )
            await exec_repo.mark_completed(execution_id)
            await run_repo.record_audit_event(
                thread_id=thread_id,
                event_type="report_completed"
                if final_status == "completed"
                else "execution_failed",
                actor="worker",
                details={"status": final_status, "attempt": attempt},
            )
            await session.commit()

        logger.info(
            "worker_execution_finished",
            worker_id=self.worker_id,
            thread_id=thread_id,
            execution_id=execution_id,
            status=result.execution_status,
        )
        return True

    async def _handle_failure(
        self,
        *,
        execution_id: str,
        thread_id: str,
        error_message: str,
        failure_category: str,
        retryable: bool,
    ) -> None:
        async with self.db.session_factory() as session:
            exec_repo = ExecutionRepository(session, is_sqlite=self.db.is_sqlite)
            run_repo = ResearchRunRepository(session)
            new_exec_status = await exec_repo.schedule_retry_or_dead_letter(
                execution_id,
                error_message=error_message,
                failure_category=failure_category,
                retryable=retryable,
                backoff_base=self.settings.worker_retry_backoff_base,
            )
            is_retry = new_exec_status == "retry_scheduled"
            await run_repo.update_lifecycle(
                thread_id,
                lifecycle_status="queued" if is_retry else "failed",
                current_stage="Retry scheduled" if is_retry else "Failed",
                failure_category=failure_category,
                safe_failure_message=(
                    "Transient error occurred; retry scheduled."
                    if is_retry
                    else "Execution failed after maximum retry attempts."
                ),
            )
            await run_repo.record_audit_event(
                thread_id=thread_id,
                event_type="execution_retried" if is_retry else "execution_failed",
                actor="worker",
                details={"failure_category": failure_category, "status": new_exec_status},
            )
            await session.commit()

    async def run_forever(self) -> None:
        """Poll for eligible executions until shutdown is requested."""
        logger.info("worker_starting", worker_id=self.worker_id)
        while not self._stop_event.is_set():
            try:
                worked = await self.process_one()
                if not worked:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=self.settings.worker_poll_interval,
                    )
            except TimeoutError:
                continue
            except Exception as exc:
                logger.exception(
                    "worker_loop_error",
                    worker_id=self.worker_id,
                    error_type=type(exc).__name__,
                )
                await asyncio.sleep(self.settings.worker_poll_interval)
        logger.info("worker_stopped", worker_id=self.worker_id)


async def _run_worker_cli() -> None:
    settings = get_settings()
    configure_logging(log_level=settings.log_level, app_env=settings.app_env)
    db = DatabaseManager(settings)
    await db.verify_connectivity()

    from talent_scout.api.dependencies import _DEMO_RECORDS, _build_demo_mock_llm
    from talent_scout.providers.jobs.mock import MockJobProvider

    provider: BaseJobProvider = (
        MockJobProvider(records=_DEMO_RECORDS, provider_reported_count=3)
        if settings.api_use_mock_dependencies
        else AdzunaJobProvider.from_settings(settings)
    )
    llm: BaseLLMClient = (
        _build_demo_mock_llm()
        if settings.api_use_mock_dependencies
        else create_llm_client(settings)
    )

    worker = ResearchWorker(db=db, settings=settings, provider=provider, llm=llm)
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, worker.request_shutdown)

    try:
        await worker.run_forever()
    finally:
        await db.dispose()


if __name__ == "__main__":
    asyncio.run(_run_worker_cli())
