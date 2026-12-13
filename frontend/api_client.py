"""HTTP API client for communicating with the Talent Market Scout FastAPI backend."""

from typing import Any

import httpx


class ApiClientError(Exception):
    """Structured error raised when the backend API fails or is unreachable."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str = "api_error",
        field_errors: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.field_errors = field_errors or []


class TalentScoutApiClient:
    """Synchronous HTTPX client used by Streamlit to call FastAPI endpoints."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:8000",
        timeout: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._external_client = client

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        expect_json: bool = True,
    ) -> Any:
        url = f"{self._base_url}{path}"
        try:
            if self._external_client is not None:
                response = self._external_client.request(method, url, json=json)
            else:
                with httpx.Client(timeout=self._timeout) as client:
                    response = client.request(method, url, json=json)
        except httpx.TimeoutException as exc:
            raise ApiClientError(
                f"Backend request timed out after {self._timeout}s.",
                code="timeout",
            ) from exc
        except httpx.RequestError as exc:
            raise ApiClientError(
                f"Unable to reach backend at {self._base_url}.",
                code="backend_unavailable",
            ) from exc

        if response.status_code >= 400:
            code = f"http_{response.status_code}"
            message = f"Backend returned HTTP {response.status_code}."
            field_errors: list[dict[str, str]] = []
            try:
                err_payload = response.json()
                if isinstance(err_payload, dict):
                    code = str(err_payload.get("code") or code)
                    message = str(
                        err_payload.get("message") or err_payload.get("detail") or message
                    )
                    raw_fields = err_payload.get("field_errors")
                    if isinstance(raw_fields, list):
                        field_errors = [f for f in raw_fields if isinstance(f, dict)]
            except ValueError:
                pass
            raise ApiClientError(
                message,
                status_code=response.status_code,
                code=code,
                field_errors=field_errors,
            )

        if not expect_json:
            return response.text

        try:
            return response.json()
        except ValueError as exc:
            raise ApiClientError(
                "Backend returned malformed JSON.",
                status_code=response.status_code,
                code="malformed_response",
            ) from exc

    def check_health(self) -> dict[str, Any]:
        """Call GET /health/ready."""
        data = self._request("GET", "/health/ready")
        if not isinstance(data, dict):
            raise ApiClientError("Unexpected health payload.", code="malformed_response")
        return data

    def create_research(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Call POST /api/v1/research."""
        data = self._request("POST", "/api/v1/research", json=payload)
        if not isinstance(data, dict):
            raise ApiClientError("Unexpected create_research payload.", code="malformed_response")
        return data

    def get_status(self, thread_id: str) -> dict[str, Any]:
        """Call GET /api/v1/research/{thread_id}."""
        data = self._request("GET", f"/api/v1/research/{thread_id}")
        if not isinstance(data, dict):
            raise ApiClientError("Unexpected status payload.", code="malformed_response")
        return data

    def approve_plan(self, thread_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Call POST /api/v1/research/{thread_id}/approve."""
        data = self._request("POST", f"/api/v1/research/{thread_id}/approve", json=payload)
        if not isinstance(data, dict):
            raise ApiClientError("Unexpected approval payload.", code="malformed_response")
        return data

    def get_report(self, thread_id: str) -> dict[str, Any]:
        """Call GET /api/v1/research/{thread_id}/report."""
        data = self._request("GET", f"/api/v1/research/{thread_id}/report")
        if not isinstance(data, dict):
            raise ApiClientError("Unexpected report payload.", code="malformed_response")
        return data

    def download_markdown(self, thread_id: str) -> str:
        """Call GET /api/v1/research/{thread_id}/report/markdown."""
        text = self._request(
            "GET",
            f"/api/v1/research/{thread_id}/report/markdown",
            expect_json=False,
        )
        return str(text)

    def download_json(self, thread_id: str) -> str:
        """Call GET /api/v1/research/{thread_id}/report/json."""
        text = self._request(
            "GET",
            f"/api/v1/research/{thread_id}/report/json",
            expect_json=False,
        )
        return str(text)
