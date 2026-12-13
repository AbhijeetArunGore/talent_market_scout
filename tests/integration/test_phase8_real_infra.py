"""Real PostgreSQL and Redis integration tests (opt-in via TMS_TEST_* env vars).

Never modifies existing user databases or flushes shared Redis instances.
"""

import asyncio
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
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
from talent_scout.persistence.checkpointer import open_checkpointer
from talent_scout.persistence.database import DatabaseManager
from talent_scout.persistence.redis_client import RateLimitExceededError, RedisManager
from talent_scout.persistence.repositories import (
    ExecutionRepository,
    ResearchRunRepository,
)
from talent_scout.services.research import (
    get_market_research_status,
    resume_market_research,
    start_market_research,
)
from talent_scout.worker import ResearchWorker

_PG_URL = os.getenv("TMS_TEST_DATABASE_URL")
_REDIS_URL = os.getenv("TMS_TEST_REDIS_URL")
_REQUIRE_REAL = os.getenv("TMS_REQUIRE_REAL_INFRA") == "1"


def _ensure_env(value: str | None, name: str) -> str:
    if value:
        return value
    if _REQUIRE_REAL:
        pytest.fail(f"{name} must be set when TMS_REQUIRE_REAL_INFRA=1.")
    pytest.skip(f"{name} not set.")


def _pg_settings() -> Settings:
    assert _PG_URL is not None
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="postgres",
        database_url=SecretStr(_PG_URL),
        redis_url=SecretStr(_REDIS_URL) if _REDIS_URL else None,
        worker_embedded_in_api=False,
        worker_max_attempts=3,
        worker_lease_seconds=30,
    )


@pytest.mark.anyio
async def test_real_postgres_migrations_crud_skip_locked_and_checkpointing() -> None:
    """Verify Alembic, repositories, SKIP LOCKED, lease recovery, and AsyncPostgresSaver."""
    pg_url = _ensure_env(_PG_URL, "TMS_TEST_DATABASE_URL")
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", pg_url)
    # Run Alembic in a worker thread because env.py calls asyncio.run()
    await asyncio.to_thread(command.upgrade, cfg, "head")

    settings = _pg_settings()
    db = DatabaseManager(settings)
    tid = f"pg-test-{uuid4().hex[:8]}"

    try:
        await db.verify_connectivity()

        async with db.session_factory() as session:
            run_repo = ResearchRunRepository(session)
            exec_repo = ExecutionRepository(session, is_sqlite=False)
            await run_repo.create_run(
                thread_id=tid,
                request_payload={"job_role": "Applied AI Engineer"},
                lifecycle_status="queued",
                current_stage="Queued",
            )
            _, created = await exec_repo.enqueue_execution(
                thread_id=tid,
                decision_payload={"decision": "approve"},
                max_attempts=3,
            )
            assert created is True
            await session.commit()

        # Rollback on duplicate thread_id
        async with db.session_factory() as session:
            run_repo = ResearchRunRepository(session)
            with pytest.raises(IntegrityError):
                await run_repo.create_run(
                    thread_id=tid,
                    request_payload={"job_role": "Dup"},
                    lifecycle_status="initialized",
                    current_stage="Init",
                )
            await session.rollback()

        # Real PostgreSQL SELECT ... FOR UPDATE SKIP LOCKED competition
        async def _claim(worker_name: str) -> str | None:
            async with db.session_factory() as s:
                er = ExecutionRepository(s, is_sqlite=False)
                c = await er.claim_next_execution(worker_id=worker_name, lease_seconds=10)
                await s.commit()
                return c.id if c else None

        res_a, res_b = await asyncio.gather(_claim("pg-w1"), _claim("pg-w2"))
        claimed = [r for r in (res_a, res_b) if r is not None]
        assert len(claimed) == 1

        # Lease expiry recovery
        future = datetime.now(UTC) + timedelta(seconds=60)
        async with db.session_factory() as s:
            er = ExecutionRepository(s, is_sqlite=False)
            recovered = await er.claim_next_execution(
                worker_id="pg-recovery", lease_seconds=30, now=future
            )
            assert recovered is not None
            await er.mark_completed(recovered.id)
            await s.commit()

        # Real AsyncPostgresSaver HITL checkpoint save, retrieve, and resume
        ckpt_tid = f"pg-ckpt-{uuid4().hex[:8]}"
        provider = SpyMockProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
        llm = _build_happy_llm()

        async with open_checkpointer(settings) as saver:
            started = await start_market_research(
                "Analyze Python engineers in Bangalore",
                provider=provider,
                llm=llm,
                settings=settings,
                checkpointer=saver,
                thread_id=ckpt_tid,
            )
            assert started.execution_status == "awaiting_approval"

        async with open_checkpointer(settings) as saver2:
            st = await get_market_research_status(
                ckpt_tid,
                provider=provider,
                llm=llm,
                settings=settings,
                checkpointer=saver2,
            )
            assert st.found is True
            assert st.execution_status == "awaiting_approval"
            resumed = await resume_market_research(
                ckpt_tid,
                {"decision": "approve"},
                provider=provider,
                llm=llm,
                settings=settings,
                checkpointer=saver2,
            )
            assert resumed.execution_status == "completed"
    finally:
        await db.dispose()


@pytest.mark.anyio
async def test_real_redis_cache_ttl_rate_limit_and_failure_policy() -> None:
    """Verify real Redis PING, cache TTL/invalidation, concurrent rate limit, and fail-closed."""
    redis_url = _ensure_env(_REDIS_URL, "TMS_TEST_REDIS_URL")
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        redis_url=SecretStr(redis_url),
        redis_cache_ttl_seconds=10,
        rate_limit_enabled=True,
        rate_limit_fail_closed=True,
    )
    rm = RedisManager(settings)
    prefix = f"tms:test:{uuid4().hex[:8]}"
    cache_key = f"{prefix}:brief"

    try:
        assert await rm.ping() is True
        assert await rm.get_cached_json(cache_key) is None
        await rm.set_cached_json(cache_key, '{"status":"ok"}', ttl_seconds=1)
        assert await rm.get_cached_json(cache_key) == '{"status":"ok"}'
        await asyncio.sleep(1.2)
        assert await rm.get_cached_json(cache_key) is None

        await rm.set_cached_json(cache_key, '{"status":"ok2"}', ttl_seconds=30)
        await rm.invalidate_key(cache_key)
        assert await rm.get_cached_json(cache_key) is None

        # Concurrent rate-limiting atomicity
        scope = f"scope-{prefix}"
        results = await asyncio.gather(
            *[
                rm.check_rate_limit(scope=scope, client_id="ci-client", limit_per_minute=3)
                for _ in range(5)
            ],
            return_exceptions=True,
        )
        rejections = [r for r in results if isinstance(r, RateLimitExceededError)]
        assert len(rejections) == 2
    finally:
        await rm.close()

    # Fail-closed against unreachable Redis port
    bad_settings = settings.model_copy(
        update={
            "redis_url": SecretStr("redis://127.0.0.1:59999/0"),
            "redis_timeout": 0.5,
            "rate_limit_fail_closed": True,
        }
    )
    rm_bad = RedisManager(bad_settings)
    try:
        with pytest.raises(ExternalServiceError):
            await rm_bad.check_rate_limit(scope="bad", client_id="ci-client", limit_per_minute=5)
    finally:
        await rm_bad.close()


@pytest.mark.anyio
async def test_combined_api_worker_postgres_and_redis_e2e() -> None:
    """Verify full API -> Postgres -> Worker -> Postgres/Redis -> API restart flow."""
    _ensure_env(_PG_URL, "TMS_TEST_DATABASE_URL")
    _ensure_env(_REDIS_URL, "TMS_TEST_REDIS_URL")
    settings = _pg_settings()
    provider = SpyMockProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    llm = _build_happy_llm()

    app1 = create_app(settings=settings)
    app1.state.job_provider_override = provider
    app1.state.llm_client_override = llm

    with TestClient(app1) as client1:
        ready = client1.get("/health/ready")
        assert ready.status_code == 200
        assert ready.json()["dependencies"]["postgres"]["status"] == "ok"
        assert ready.json()["dependencies"]["redis"]["status"] == "ok"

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

    worker_db = DatabaseManager(settings)
    try:
        worker = ResearchWorker(db=worker_db, settings=settings, provider=provider, llm=llm)
        assert await worker.process_one() is True
    finally:
        await worker_db.dispose()

    app2 = create_app(settings=settings)
    with TestClient(app2) as client2:
        rep = client2.get(f"/api/v1/research/{tid}/report")
        assert rep.status_code == 200
        assert rep.json()["market_brief"]["market_overview"]["unique_postings_analysed"] == 3
