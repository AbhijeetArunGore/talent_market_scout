"""Async repositories for research runs, reports, durable executions, and audit events."""

import random
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, desc, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from talent_scout.persistence.models import (
    AuditEventModel,
    ExecutionRecordModel,
    MarketReportModel,
    ResearchRunModel,
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ResearchRunRepository:
    """CRUD and paginated query repository for ResearchRunModel and AuditEventModel."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_run(
        self,
        *,
        thread_id: str,
        request_payload: dict[str, Any],
        lifecycle_status: str,
        current_stage: str,
        approval_status: str | None = None,
        approval_request: dict[str, Any] | None = None,
        correlation_id: str | None = None,
        warnings: list[str] | None = None,
    ) -> ResearchRunModel:
        """Create a new research run record."""
        run = ResearchRunModel(
            thread_id=thread_id,
            request_payload=request_payload,
            lifecycle_status=lifecycle_status,
            current_stage=current_stage,
            approval_status=approval_status,
            approval_request=approval_request,
            correlation_id=correlation_id,
            warnings=warnings or [],
        )
        self.session.add(run)
        await self.session.flush()
        return run

    async def get_by_thread_id(self, thread_id: str) -> ResearchRunModel | None:
        """Fetch a research run by its stable thread_id."""
        stmt = select(ResearchRunModel).where(ResearchRunModel.thread_id == thread_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_runs(
        self,
        *,
        limit: int = 20,
        offset: int = 0,
        status_filter: str | None = None,
    ) -> tuple[list[ResearchRunModel], int]:
        """Return paginated research runs ordered newest-first plus total count."""
        base = select(ResearchRunModel)
        count_stmt = select(func.count(ResearchRunModel.id))
        if status_filter:
            base = base.where(ResearchRunModel.lifecycle_status == status_filter)
            count_stmt = count_stmt.where(ResearchRunModel.lifecycle_status == status_filter)

        total = int((await self.session.execute(count_stmt)).scalar_one())
        items_stmt = base.order_by(desc(ResearchRunModel.created_at)).limit(limit).offset(offset)
        items = list((await self.session.execute(items_stmt)).scalars().all())
        return items, total

    async def update_lifecycle(
        self,
        thread_id: str,
        *,
        lifecycle_status: str | None = None,
        current_stage: str | None = None,
        approval_status: str | None = None,
        approved_research_plan: dict[str, Any] | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
        failure_category: str | None = None,
        safe_failure_message: str | None = None,
        execution_attempt: int | None = None,
        warnings: list[str] | None = None,
    ) -> ResearchRunModel | None:
        """Update lifecycle fields on an existing research run."""
        run = await self.get_by_thread_id(thread_id)
        if run is None:
            return None
        if lifecycle_status is not None:
            run.lifecycle_status = lifecycle_status
        if current_stage is not None:
            run.current_stage = current_stage
        if approval_status is not None:
            run.approval_status = approval_status
        if approved_research_plan is not None:
            run.approved_research_plan = approved_research_plan
        if started_at is not None:
            run.started_at = started_at
        if completed_at is not None:
            run.completed_at = completed_at
        if failure_category is not None:
            run.failure_category = failure_category
        if safe_failure_message is not None:
            run.safe_failure_message = safe_failure_message
        if execution_attempt is not None:
            run.execution_attempt = execution_attempt
        if warnings is not None:
            run.warnings = warnings
        run.updated_at = _utc_now()
        await self.session.flush()
        return run

    async def record_audit_event(
        self,
        *,
        thread_id: str,
        event_type: str,
        actor: str = "system",
        details: dict[str, Any] | None = None,
        correlation_id: str | None = None,
    ) -> AuditEventModel:
        """Append an audit event to the lifecycle log."""
        event = AuditEventModel(
            thread_id=thread_id,
            event_type=event_type,
            actor=actor,
            details=details or {},
            correlation_id=correlation_id,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def list_audit_events(self, thread_id: str) -> list[AuditEventModel]:
        """Return chronological audit events for a thread."""
        stmt = (
            select(AuditEventModel)
            .where(AuditEventModel.thread_id == thread_id)
            .order_by(AuditEventModel.created_at)
        )
        return list((await self.session.execute(stmt)).scalars().all())


class MarketReportRepository:
    """Idempotent persistence for validated MarketBrief reports."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_report(
        self,
        *,
        thread_id: str,
        report_id: str,
        schema_version: str,
        report_status: str,
        market_brief_json: dict[str, Any],
        generated_at: datetime,
        methodology_version: str,
    ) -> MarketReportModel:
        """Persist or idempotently update the MarketBrief for thread_id."""
        existing = await self.get_by_thread_id(thread_id)
        if existing is not None:
            existing.report_status = report_status
            existing.market_brief_json = market_brief_json
            existing.generated_at = generated_at
            existing.updated_at = _utc_now()
            await self.session.flush()
            return existing

        model = MarketReportModel(
            report_id=report_id,
            thread_id=thread_id,
            schema_version=schema_version,
            report_status=report_status,
            market_brief_json=market_brief_json,
            generated_at=generated_at,
            methodology_version=methodology_version,
        )
        self.session.add(model)
        await self.session.flush()
        return model

    async def get_by_thread_id(self, thread_id: str) -> MarketReportModel | None:
        """Fetch persisted MarketBrief by thread_id."""
        stmt = select(MarketReportModel).where(MarketReportModel.thread_id == thread_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()


class ExecutionRepository:
    """Durable work queue with SKIP LOCKED / atomic lease claiming and backoff retries."""

    _ACTIVE_STATUSES = ("pending", "claimed", "retry_scheduled")

    def __init__(self, session: AsyncSession, *, is_sqlite: bool = False) -> None:
        self.session = session
        self.is_sqlite = is_sqlite

    async def enqueue_execution(
        self,
        *,
        thread_id: str,
        decision_payload: dict[str, Any],
        max_attempts: int = 3,
    ) -> tuple[ExecutionRecordModel, bool]:
        """Idempotently enqueue an execution; returns (record, created_new)."""
        stmt = select(ExecutionRecordModel).where(
            and_(
                ExecutionRecordModel.thread_id == thread_id,
                ExecutionRecordModel.execution_status.in_(self._ACTIVE_STATUSES),
            )
        )
        existing = (await self.session.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            return existing, False

        record = ExecutionRecordModel(
            thread_id=thread_id,
            execution_status="pending",
            attempt_count=0,
            max_attempts=max_attempts,
            decision_payload=decision_payload,
        )
        self.session.add(record)
        await self.session.flush()
        return record, True

    async def claim_next_execution(
        self,
        *,
        worker_id: str,
        lease_seconds: int = 120,
        now: datetime | None = None,
    ) -> ExecutionRecordModel | None:
        """Atomically claim one eligible execution (pending, due retry, or expired lease)."""
        ref_now = now or _utc_now()
        lease_until = ref_now + timedelta(seconds=lease_seconds)

        eligible_filter = or_(
            ExecutionRecordModel.execution_status == "pending",
            and_(
                ExecutionRecordModel.execution_status == "retry_scheduled",
                or_(
                    ExecutionRecordModel.next_retry_at.is_(None),
                    ExecutionRecordModel.next_retry_at <= ref_now,
                ),
            ),
            and_(
                ExecutionRecordModel.execution_status == "claimed",
                ExecutionRecordModel.lease_expires_at.is_not(None),
                ExecutionRecordModel.lease_expires_at <= ref_now,
            ),
        )

        if not self.is_sqlite:
            stmt = (
                select(ExecutionRecordModel)
                .where(eligible_filter)
                .order_by(ExecutionRecordModel.created_at)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            candidate = (await self.session.execute(stmt)).scalar_one_or_none()
            if candidate is None:
                return None
            candidate.execution_status = "claimed"
            candidate.worker_id = worker_id
            candidate.lease_expires_at = lease_until
            candidate.attempt_count += 1
            candidate.updated_at = ref_now
            await self.session.flush()
            return candidate

        # SQLite fallback: atomic conditional UPDATE verifying rowcount == 1
        select_stmt = (
            select(ExecutionRecordModel.id, ExecutionRecordModel.attempt_count)
            .where(eligible_filter)
            .order_by(ExecutionRecordModel.created_at)
            .limit(1)
        )
        row = (await self.session.execute(select_stmt)).first()
        if row is None:
            return None

        target_id, current_attempts = row[0], int(row[1])
        upd = (
            update(ExecutionRecordModel)
            .where(
                and_(
                    ExecutionRecordModel.id == target_id,
                    ExecutionRecordModel.attempt_count == current_attempts,
                    eligible_filter,
                )
            )
            .values(
                execution_status="claimed",
                worker_id=worker_id,
                lease_expires_at=lease_until,
                attempt_count=current_attempts + 1,
                updated_at=ref_now,
            )
        )
        res = await self.session.execute(upd)
        if int(getattr(res, "rowcount", 0) or 0) != 1:
            return None
        await self.session.flush()
        return (
            await self.session.execute(
                select(ExecutionRecordModel).where(ExecutionRecordModel.id == target_id)
            )
        ).scalar_one()

    async def mark_completed(self, execution_id: str) -> None:
        """Mark an execution record as completed."""
        now = _utc_now()
        stmt = (
            update(ExecutionRecordModel)
            .where(ExecutionRecordModel.id == execution_id)
            .values(
                execution_status="completed",
                lease_expires_at=None,
                completed_at=now,
                updated_at=now,
            )
        )
        await self.session.execute(stmt)
        await self.session.flush()

    async def schedule_retry_or_dead_letter(
        self,
        execution_id: str,
        *,
        error_message: str,
        failure_category: str,
        retryable: bool,
        backoff_base: float = 2.0,
        now: datetime | None = None,
    ) -> str:
        """Transition failed execution to retry_scheduled (with jitter) or dead_letter."""
        ref_now = now or _utc_now()
        rec = (
            await self.session.execute(
                select(ExecutionRecordModel).where(ExecutionRecordModel.id == execution_id)
            )
        ).scalar_one_or_none()
        if rec is None:
            return "not_found"

        rec.last_error = error_message[:1000]
        rec.failure_category = failure_category
        rec.lease_expires_at = None
        rec.updated_at = ref_now

        if retryable and rec.attempt_count < rec.max_attempts:
            delay = backoff_base * (2 ** max(0, rec.attempt_count - 1))
            jitter = random.uniform(0.0, delay * 0.25)
            rec.execution_status = "retry_scheduled"
            rec.next_retry_at = ref_now + timedelta(seconds=delay + jitter)
        else:
            rec.execution_status = "dead_letter"
            rec.next_retry_at = None

        await self.session.flush()
        return rec.execution_status

    async def count_pending(self) -> int:
        """Count pending or retry-scheduled executions for observability."""
        stmt = select(func.count(ExecutionRecordModel.id)).where(
            ExecutionRecordModel.execution_status.in_(["pending", "retry_scheduled"])
        )
        return int((await self.session.execute(stmt)).scalar_one())
