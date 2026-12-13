"""Integration tests for FastAPI v1 research, approval, and report endpoints."""

import asyncio
import time
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import SecretStr
from tests.fixtures.adzuna_fixtures import (
    SYNTHETIC_ADZUNA_PAGE_1,
    SYNTHETIC_ADZUNA_PAGE_2,
)
from tests.integration.test_agent_graph import _build_happy_llm
from tests.integration.test_hitl_checkpointing import SpyMockProvider

from talent_scout.config.settings import Settings
from talent_scout.main import create_app
from talent_scout.persistence.models import Base
from talent_scout.providers.jobs.mock import MockJobProvider


def _api_test_app(
    tmp_path: Path,
    *,
    provider: MockJobProvider | None = None,
) -> TestClient:
    app_db_path = tmp_path / "api_app.sqlite"
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        checkpoint_backend="sqlite",
        checkpoint_sqlite_path=str(tmp_path / "api_test.sqlite"),
        database_url=SecretStr(f"sqlite+aiosqlite:///{app_db_path.as_posix()}"),
        api_allowed_origins=["http://localhost:8501"],
    )
    app = create_app(settings=settings)

    async def _init_tables() -> None:
        async with app.state.db_manager.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_init_tables())
    app.state.job_provider_override = provider or SpyMockProvider(
        records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2]
    )
    app.state.llm_client_override = _build_happy_llm()
    return TestClient(app)


def _poll_until_settled(client: TestClient, thread_id: str) -> dict[str, object]:
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        resp = client.get(f"/api/v1/research/{thread_id}")
        assert resp.status_code == 200
        data: dict[str, object] = resp.json()
        if data["workflow_status"] != "running":
            return data
        time.sleep(0.05)
    raise AssertionError("Background task did not settle within 5s")


def test_health_ready_verifies_checkpointer_without_leaking_paths(
    tmp_path: Path,
) -> None:
    """GET /health/ready verifies SQLite checkpointer without exposing filesystem paths."""
    with _api_test_app(tmp_path) as client:
        resp = client.get("/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["dependencies"]["checkpointer"]["status"] == "ok"
    assert str(tmp_path) not in resp.text


def test_api_full_hitl_lifecycle_and_exports(tmp_path: Path) -> None:
    """Create -> Pause -> Approve -> Poll -> Report -> Markdown/JSON export."""
    provider = SpyMockProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    with _api_test_app(tmp_path, provider=provider) as client:
        create_resp = client.post(
            "/api/v1/research",
            json={
                "job_role": "Applied AI Engineer",
                "skills": ["Python", "FastAPI"],
                "locations": ["Bangalore"],
                "country": "in",
                "max_results": 20,
            },
        )
        assert create_resp.status_code == 201
        created = create_resp.json()
        tid = created["thread_id"]
        assert created["status"] == "awaiting_approval"
        assert created["next_required_action"] == "approve_plan"
        assert len(provider.search_calls) == 0

        # Report is not ready before approval
        not_ready = client.get(f"/api/v1/research/{tid}/report")
        assert not_ready.status_code == 409

        # Approve plan
        approve_resp = client.post(
            f"/api/v1/research/{tid}/approve",
            json={"decision": "approve", "reason": "Proceed"},
        )
        assert approve_resp.status_code == 202

        settled = _poll_until_settled(client, tid)
        assert settled["workflow_status"] == "completed"
        assert settled["has_report"] is True
        assert len(provider.search_calls) == 1

        # Duplicate approval is safely rejected with 409
        dup_resp = client.post(
            f"/api/v1/research/{tid}/approve",
            json={"decision": "approve"},
        )
        assert dup_resp.status_code == 409

        # Fetch report + exports
        rep = client.get(f"/api/v1/research/{tid}/report")
        assert rep.status_code == 200
        assert rep.json()["market_brief"]["metadata"]["report_status"] in {
            "COMPLETE",
            "PARTIAL",
        }

        md = client.get(f"/api/v1/research/{tid}/report/markdown")
        assert md.status_code == 200
        assert "text/markdown" in md.headers["content-type"]
        assert "# Talent Market Brief" in md.text

        js = client.get(f"/api/v1/research/{tid}/report/json")
        assert js.status_code == 200
        assert "application/json" in js.headers["content-type"]


def test_api_edit_and_approve_and_reject(tmp_path: Path) -> None:
    """Verify edit_and_approve uses edited query and reject terminates with 0 retrieval."""
    provider = SpyMockProvider(records=[*SYNTHETIC_ADZUNA_PAGE_1, *SYNTHETIC_ADZUNA_PAGE_2])
    with _api_test_app(tmp_path, provider=provider) as client:
        # 1. Reject flow
        r1 = client.post(
            "/api/v1/research",
            json={"job_role": "Python Developer", "country": "in"},
        ).json()
        rej = client.post(
            f"/api/v1/research/{r1['thread_id']}/approve",
            json={"decision": "reject", "reason": "Out of scope"},
        )
        assert rej.status_code == 202
        assert rej.json()["status"] == "rejected"
        assert len(provider.search_calls) == 0

        # 2. Edit and approve flow
        r2 = client.post(
            "/api/v1/research",
            json={"job_role": "Python Developer", "country": "in"},
        ).json()
        edit_resp = client.post(
            f"/api/v1/research/{r2['thread_id']}/approve",
            json={
                "decision": "edit_and_approve",
                "edits": {
                    "search_queries": [
                        {
                            "job_title": "Staff Python Engineer",
                            "location": "Hyderabad",
                            "country": "in",
                            "keywords": ["FastAPI"],
                            "rationale": "Edited scope",
                        }
                    ],
                    "max_jobs": 2,
                },
            },
        )
        assert edit_resp.status_code == 202
        settled = _poll_until_settled(client, r2["thread_id"])
        assert settled["workflow_status"] == "completed"
        assert provider.search_calls[0].job_title == "Staff Python Engineer"


def test_api_validation_unknown_thread_and_insufficient_evidence(
    tmp_path: Path,
) -> None:
    """Verify 422 validation errors, 404 unknown thread, and 422 insufficient evidence."""
    empty_provider = SpyMockProvider(records=[])
    with _api_test_app(tmp_path, provider=empty_provider) as client:
        bad_req = client.post("/api/v1/research", json={"job_role": " ", "country": "in"})
        assert bad_req.status_code == 422
        assert bad_req.json()["code"] == "request_validation_error"
        assert bad_req.json()["field_errors"]

        missing = client.get("/api/v1/research/nonexistent-thread-1")
        assert missing.status_code == 404

        created = client.post(
            "/api/v1/research",
            json={"job_role": "Rare Role", "country": "in"},
        ).json()
        tid = created["thread_id"]
        client.post(f"/api/v1/research/{tid}/approve", json={"decision": "approve"})
        settled = _poll_until_settled(client, tid)
        assert settled["workflow_status"] == "no_jobs_found"

        rep = client.get(f"/api/v1/research/{tid}/report")
        assert rep.status_code == 422


def test_api_cors_restricts_unlisted_origin(tmp_path: Path) -> None:
    """Unlisted origins do not receive Access-Control-Allow-Origin."""
    with _api_test_app(tmp_path) as client:
        ok_cors = client.get("/health/live", headers={"Origin": "http://localhost:8501"})
        assert ok_cors.headers.get("access-control-allow-origin") == "http://localhost:8501"

        bad_cors = client.get("/health/live", headers={"Origin": "https://evil.example.com"})
        assert "access-control-allow-origin" not in bad_cors.headers
