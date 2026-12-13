"""Integration tests for Phase 8 persistence, worker leases, Redis, and API."""

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import IntegrityError
from tests.fixtures.adzuna_fixtures import (
    SYNTHETIC_ADZUNA_PAGE_1,
    SYNTHETIC_ADZUNA_PAGE_2,
)
from tests.integration.test_agent_graph import _build_happy_llm
from tests.integration.test_hitl_checkpointing import SpyMockProvider

from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError
from talent_scout.main import create_app
from talent_scout.persistence.database import DatabaseManager
from talent_scout.persistence.models import Base
from talent_scout.persistence.redis_client import RateLimitExceededError, RedisManager
from talent_scout.persistence.repositories import (
    ExecutionRepository,
    ResearchRunRepository,
)
from talent_scout.worker import ResearchWorker


def _db_settings(tmp_path: Path) -> Settings:
    db_path = tmp_path / "phase8_app.sqlite"
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="sqlite",
        checkpoint_sqlite_path=str(tmp_path / "phase8_ckpt.sqlite"),
        database_url=SecretStr(f"sqlite+aiosqlite:///{db_path.as_posix()}"),
        worker_embedded_in_api=False,
        worker_max_attempts=3,
        worker_lease_seconds=30,
    )


def test_alembic_upgrade_and_downgrade_on_fresh_db(tmp_path: Path) -> None:
    """Verify Alembic migration 0001 upgrades and downgrades cleanly on a fresh database."""
    db_file = tmp_path / "alembic_fresh.sqlite"
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", f"sqlite+aiosqlite:///{db_file.as_posix()}")

    command.upgrade(cfg, "head")
    assert db_file.exists()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.mark.anyio
async def test_repository_crud_uniqueness_pagination_and_rollback(tmp_path: Path) -> None:
    """Verify ResearchRunRepository uniqueness, pagination, audit events, and rollback."""
    settings = _db_settings(tmp_path)
    db = DatabaseManager(settings)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    try:
        async with db.session_factory() as session:
            repo = ResearchRunRepository(session)
            await repo.create_run(
                thread_id="t-1",
                request_payload={"job_role": "AI Engineer"},
                lifecycle_status="awaiting_approval",
                current_stage="Waiting",
            )
            await repo.create_run(
                thread_id="t-2",
                request_payload={"job_role": "Python Dev"},
                lifecycle_status="completed",
                current_stage="Completed",
            )
            await repo.record_audit_event(
                thread_id="t-1", event_type="research_created", actor="api"
            )
            await session.commit()

        # Uniqueness constraint & rollback
        async with db.session_factory() as session:
            repo = ResearchRunRepository(session)
            with pytest.raises(IntegrityError):
                await repo.create_run(
                    thread_id="t-1",
                    request_payload={"job_role": "Duplicate"},
                    lifecycle_status="initialized",
                    current_stage="Init",
                )
            await session.rollback()

        # Pagination & status filter
        async with db.session_factory() as session:
            repo = ResearchRunRepository(session)
            items, total = await repo.list_runs(limit=1, offset=0)
            assert total == 2
            assert len(items) == 1

            completed_items, comp_total = await repo.list_runs(
                limit=10, offset=0, status_filter="completed"
            )
            assert comp_total == 1
            assert completed_items[0].thread_id == "t-2"
            events = await repo.list_audit_events("t-1")
            assert len(events) == 1
    finally:
        await db.dispose()


@pytest.mark.anyio
async def test_execution_idempotency_competing_workers_lease_expiry_and_retries(
    tmp_path: Path,
) -> None:
    """Verify idempotent enqueue, single-claim competition, lease expiry, and retry/DLQ."""
    settings = _db_settings(tmp_path)
    db = DatabaseManager(settings)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    try:
        async with db.session_factory() as session:
            run_repo = ResearchRunRepository(session)
            exec_repo = ExecutionRepository(session, is_sqlite=db.is_sqlite)
            await run_repo.create_run(
                thread_id="t-exec-1",
                request_payload={"job_role": "AI Engineer"},
                lifecycle_status="queued",
                current_stage="Queued",
            )
            rec1, created1 = await exec_repo.enqueue_execution(
                thread_id="t-exec-1",
                decision_payload={"decision": "approve"},
                max_attempts=2,
            )
            rec2, created2 = await exec_repo.enqueue_execution(
                thread_id="t-exec-1",
                decision_payload={"decision": "approve"},
                max_attempts=2,
            )
            assert created1 is True
            assert created2 is False
            assert rec1.id == rec2.id
            await session.commit()

        # Two workers compete: only one claims
        async def _claim(worker_name: str) -> str | None:
            async with db.session_factory() as s:
                er = ExecutionRepository(s, is_sqlite=db.is_sqlite)
                c = await er.claim_next_execution(worker_id=worker_name, lease_seconds=10)
                await s.commit()
                return c.id if c else None

        res_a, res_b = await asyncio.gather(_claim("worker-a"), _claim("worker-b"))
        claimed_ids = [r for r in (res_a, res_b) if r is not None]
        assert len(claimed_ids) == 1

        # Simulate lease expiry: a worker claiming after lease_expires_at recovers the work
        future_time = datetime.now(UTC) + timedelta(seconds=60)
        async with db.session_factory() as s:
            er = ExecutionRepository(s, is_sqlite=db.is_sqlite)
            recovered = await er.claim_next_execution(
                worker_id="worker-recovery",
                lease_seconds=30,
                now=future_time,
            )
            assert recovered is not None
            assert recovered.attempt_count == 2
            status_after_fail = await er.schedule_retry_or_dead_letter(
                recovered.id,
                error_message="Rate limited",
                failure_category="rate_limit",
                retryable=True,
                now=future_time,
            )
            # attempt_count == max_attempts (2) -> dead_letter
            assert status_after_fail == "dead_letter"
            await s.commit()
    finally:
        await db.dispose()


@pytest.mark.anyio
async def test_durable_worker_executes_and_survives_api_restart(tmp_path: Path) -> None:
    """API enqueues -> separate Worker executes -> fresh API instance serves report."""
    settings = _db_settings(tmp_path)
    db = DatabaseManager(settings)
    async with db.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await db.dispose()

    provider = SpyMockProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm = _build_happy_llm()

    app1 = create_app(settings=settings)
    app1.state.job_provider_override = provider
    app1.state.llm_client_override = llm

    with TestClient(app1) as client1:
        created = client1.post(
            "/api/v1/research",
            json={"job_role": "Applied AI Engineer", "locations": ["Bangalore"]},
        ).json()
        tid = created["thread_id"]
        approved = client1.post(
            f"/api/v1/research/{tid}/approve",
            json={"decision": "approve"},
        )
        assert approved.status_code == 202
        # Worker has NOT run yet; status is running (queued)
        st = client1.get(f"/api/v1/research/{tid}").json()
        assert st["workflow_status"] == "running"

    # Separate worker process executes the queued job
    worker_db = DatabaseManager(settings)
    try:
        worker = ResearchWorker(db=worker_db, settings=settings, provider=provider, llm=llm)
        worked = await worker.process_one()
        assert worked is True
    finally:
        await worker_db.dispose()

    # Simulate API restart: brand-new FastAPI app reads persisted report & history
    app2 = create_app(settings=settings)
    with TestClient(app2) as client2:
        hist = client2.get("/api/v1/research?limit=10&offset=0").json()
        assert hist["total"] == 1
        assert hist["items"][0]["thread_id"] == tid
        assert hist["items"][0]["lifecycle_status"] == "completed"

        rep = client2.get(f"/api/v1/research/{tid}/report")
        assert rep.status_code == 200
        assert rep.json()["market_brief"]["market_overview"]["unique_postings_analysed"] == 3


@pytest.mark.anyio
async def test_redis_cache_rate_limit_and_failure_policies(tmp_path: Path) -> None:
    """Verify Redis cache hit/miss, invalidation, rate limiting, and fail-closed/fallback."""

    class FakeRedis:
        def __init__(self, *, fail: bool = False) -> None:
            self.store: dict[str, Any] = {}
            self.fail = fail

        async def ping(self) -> bool:
            if self.fail:
                raise RedisConnectionError("down")
            return True

        async def get(self, key: str) -> Any:
            if self.fail:
                raise RedisConnectionError("down")
            return self.store.get(key)

        async def set(self, key: str, value: str, ex: int | None = None) -> None:
            if self.fail:
                raise RedisConnectionError("down")
            self.store[key] = value

        async def delete(self, key: str) -> None:
            if self.fail:
                raise RedisConnectionError("down")
            self.store.pop(key, None)

        async def incr(self, key: str) -> int:
            if self.fail:
                raise RedisConnectionError("down")
            self.store[key] = int(self.store.get(key, 0)) + 1
            return int(self.store[key])

        async def expire(self, key: str, seconds: int) -> None:
            if self.fail:
                raise RedisConnectionError("down")

    settings = _db_settings(tmp_path)
    fake = FakeRedis()
    rm = RedisManager(settings, client=fake)  # type: ignore[arg-type]

    assert await rm.get_cached_json("k1") is None
    assert rm.metrics.cache_misses == 1
    await rm.set_cached_json("k1", '{"ok":true}')
    assert await rm.get_cached_json("k1") == '{"ok":true}'
    assert rm.metrics.cache_hits == 1
    await rm.invalidate_key("k1")
    assert await rm.get_cached_json("k1") is None

    # Rate limit enforcement
    await rm.check_rate_limit(scope="test", client_id="1.2.3.4", limit_per_minute=2)
    await rm.check_rate_limit(scope="test", client_id="1.2.3.4", limit_per_minute=2)
    with pytest.raises(RateLimitExceededError):
        await rm.check_rate_limit(scope="test", client_id="1.2.3.4", limit_per_minute=2)

    # Redis down + fail_closed=True -> raises 503 ExternalServiceError
    strict_settings = settings.model_copy(update={"rate_limit_fail_closed": True})
    rm_strict = RedisManager(strict_settings, client=FakeRedis(fail=True))  # type: ignore[arg-type]
    with pytest.raises(ExternalServiceError):
        await rm_strict.check_rate_limit(scope="test", client_id="1.2.3.4", limit_per_minute=5)
