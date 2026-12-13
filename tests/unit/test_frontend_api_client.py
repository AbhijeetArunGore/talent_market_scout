"""Unit tests for the Streamlit frontend TalentScoutApiClient."""

import httpx
import pytest
from frontend.api_client import ApiClientError, TalentScoutApiClient


def test_frontend_client_success_and_exports() -> None:
    """Verify successful JSON and text/markdown responses."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/health/ready":
            return httpx.Response(200, json={"status": "ready"})
        if request.url.path == "/api/v1/research":
            return httpx.Response(201, json={"thread_id": "t-1", "status": "awaiting_approval"})
        if request.url.path == "/api/v1/research/t-1":
            return httpx.Response(200, json={"thread_id": "t-1", "workflow_status": "completed"})
        if request.url.path == "/api/v1/research/t-1/approve":
            return httpx.Response(202, json={"thread_id": "t-1", "status": "running"})
        if request.url.path == "/api/v1/research/t-1/report":
            return httpx.Response(200, json={"thread_id": "t-1", "market_brief": {}})
        if request.url.path == "/api/v1/research/t-1/report/markdown":
            return httpx.Response(200, text="# Talent Market Brief")
        if request.url.path == "/api/v1/research/t-1/report/json":
            return httpx.Response(200, text='{"schema_version": "1.0.0"}')
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        api = TalentScoutApiClient(base_url="http://test", client=http_client)
        assert api.check_health()["status"] == "ready"
        assert api.create_research({"job_role": "AI Engineer"})["thread_id"] == "t-1"
        assert api.get_status("t-1")["workflow_status"] == "completed"
        assert api.approve_plan("t-1", {"decision": "approve"})["status"] == "running"
        assert "market_brief" in api.get_report("t-1")
        assert api.download_markdown("t-1") == "# Talent Market Brief"
        assert '"1.0.0"' in api.download_json("t-1")


def test_frontend_client_handles_timeout_and_connection_errors() -> None:
    """Timeouts and connection errors map to structured ApiClientError."""

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    with httpx.Client(transport=httpx.MockTransport(timeout_handler)) as http_client:
        api = TalentScoutApiClient(base_url="http://test", timeout=5.0, client=http_client)
        with pytest.raises(ApiClientError) as exc_info:
            api.check_health()
        assert exc_info.value.code == "timeout"

    def connect_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with httpx.Client(transport=httpx.MockTransport(connect_handler)) as http_client:
        api = TalentScoutApiClient(base_url="http://test", client=http_client)
        with pytest.raises(ApiClientError) as exc_info:
            api.check_health()
        assert exc_info.value.code == "backend_unavailable"


def test_frontend_client_handles_422_500_and_malformed_json() -> None:
    """Map HTTP 422/500 and malformed JSON to structured ApiClientError."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/research":
            return httpx.Response(
                422,
                json={
                    "code": "request_validation_error",
                    "message": "Invalid input",
                    "field_errors": [{"field": "job_role", "message": "Too short"}],
                },
            )
        if request.url.path == "/health/ready":
            return httpx.Response(200, content=b"{bad-json")
        return httpx.Response(500, json={"code": "internal_error", "message": "Server error"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        api = TalentScoutApiClient(base_url="http://test", client=http_client)

        with pytest.raises(ApiClientError) as exc_422:
            api.create_research({"job_role": ""})
        assert exc_422.value.status_code == 422
        assert exc_422.value.field_errors[0]["field"] == "job_role"

        with pytest.raises(ApiClientError) as exc_500:
            api.get_status("t-1")
        assert exc_500.value.status_code == 500

        with pytest.raises(ApiClientError) as exc_bad:
            api.check_health()
        assert exc_bad.value.code == "malformed_response"
