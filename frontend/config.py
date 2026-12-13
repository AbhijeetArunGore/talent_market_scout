"""Frontend configuration loaded from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class FrontendConfig:
    """Configuration for the Streamlit UI communicating with FastAPI."""

    backend_url: str
    request_timeout: float
    poll_interval: float
    poll_timeout: float

    @classmethod
    def from_env(cls) -> "FrontendConfig":
        """Load frontend settings from environment with safe local defaults."""
        raw_url = os.getenv("FRONTEND_BACKEND_URL", "http://127.0.0.1:8000").strip()
        return cls(
            backend_url=raw_url.rstrip("/"),
            request_timeout=float(os.getenv("API_REQUEST_TIMEOUT", "60.0")),
            poll_interval=float(os.getenv("FRONTEND_POLL_INTERVAL", "1.5")),
            poll_timeout=float(os.getenv("FRONTEND_POLL_TIMEOUT", "90.0")),
        )
