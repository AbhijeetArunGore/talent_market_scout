"""Centralized Pydantic Settings configuration."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


class Settings(BaseSettings):
    """Application settings loaded from environment variables and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = Field(default="Talent Market Scout", min_length=1)
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = Field(default="0.1.0", min_length=1)
    debug: bool = False
    log_level: str = "INFO"

    # API
    api_host: str = Field(default="127.0.0.1", min_length=1)
    api_port: int = Field(default=8000, ge=1, le=65535)
    api_allowed_origins: list[str] = Field(
        default=["http://localhost:8501", "http://127.0.0.1:8501"]
    )
    api_request_timeout: float = Field(default=60.0, gt=0.0)
    api_max_request_bytes: int = Field(default=1_048_576, ge=1024)
    api_use_mock_dependencies: bool = False

    # Frontend (Phase 7)
    frontend_backend_url: str = Field(default="http://127.0.0.1:8000", min_length=1)
    frontend_poll_interval: float = Field(default=1.5, gt=0.1)
    frontend_poll_timeout: float = Field(default=90.0, gt=1.0)

    # LLM (Ollama)
    llm_provider: Literal["ollama"] = "ollama"
    ollama_base_url: str = Field(default="http://localhost:11434", min_length=1)
    ollama_model: str = Field(default="llama3.2", min_length=1)
    ollama_timeout: float = Field(default=60.0, gt=0.0)

    # Agent Orchestration (Phase 3)
    agent_max_search_queries: int = Field(default=3, ge=1, le=10)
    agent_max_jobs: int = Field(default=100, ge=1, le=500)
    agent_max_iterations: int = Field(default=10, ge=1, le=50)
    agent_execution_timeout: float = Field(default=120.0, gt=0.0)

    # Checkpointing (Phase 4 & 8)
    checkpoint_backend: Literal["sqlite", "memory", "postgres"] = "sqlite"
    checkpoint_sqlite_path: str = Field(
        default="data/checkpoints/talent_scout.sqlite", min_length=1
    )
    checkpoint_busy_timeout: float = Field(default=5.0, gt=0.0)

    # Analytics & Confidence Policy (Phase 5)
    confidence_min_sample_adequate: int = Field(default=20, ge=1)
    confidence_min_sample_strong: int = Field(default=50, ge=1)
    compensation_min_sample_quartiles: int = Field(default=4, ge=2)

    # Structured Reporting & Reliability (Phase 6)
    report_max_llm_retries: int = Field(default=2, ge=0, le=5)
    report_min_postings_sufficient: int = Field(default=1, ge=1)
    report_min_postings_complete: int = Field(default=5, ge=1)

    # Job provider (Adzuna) — optional at foundation startup
    adzuna_base_url: str = Field(default="https://api.adzuna.com/v1/api", min_length=1)
    adzuna_app_id: SecretStr | None = None
    adzuna_app_key: SecretStr | None = None
    adzuna_country: str = Field(default="in", min_length=2, max_length=2)
    adzuna_results_per_page: int = Field(default=50, ge=1, le=50)
    adzuna_max_pages: int = Field(default=5, ge=1, le=20)
    adzuna_timeout: float = Field(default=15.0, gt=0.0)
    adzuna_max_retries: int = Field(default=3, ge=0, le=10)

    # Persistence & Cache (Phase 8)
    database_url: SecretStr | None = None
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=10, ge=0, le=100)
    db_pool_timeout: float = Field(default=10.0, gt=0.0)
    db_statement_timeout_ms: int = Field(default=10000, ge=500)
    db_ssl_mode: str | None = None

    redis_url: SecretStr | None = None
    redis_timeout: float = Field(default=2.0, gt=0.0)
    redis_cache_ttl_seconds: int = Field(default=300, ge=10)
    rate_limit_enabled: bool = True
    rate_limit_create_per_minute: int = Field(default=10, ge=1)
    rate_limit_approve_per_minute: int = Field(default=20, ge=1)
    rate_limit_report_per_minute: int = Field(default=60, ge=1)
    rate_limit_fail_closed: bool = False

    # Durable Worker (Phase 8)
    worker_embedded_in_api: bool = True
    worker_poll_interval: float = Field(default=1.0, gt=0.1)
    worker_concurrency: int = Field(default=2, ge=1, le=16)
    worker_lease_seconds: int = Field(default=120, ge=10)
    worker_max_attempts: int = Field(default=3, ge=1, le=10)
    worker_retry_backoff_base: float = Field(default=2.0, gt=0.0)
    worker_shutdown_timeout: float = Field(default=10.0, gt=0.5)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        """Normalize and validate log level."""
        normalized = value.strip().upper()
        if normalized not in VALID_LOG_LEVELS:
            raise ValueError(
                f"Invalid log_level '{value}'. Must be one of {sorted(VALID_LOG_LEVELS)}."
            )
        return normalized

    @field_validator("adzuna_country")
    @classmethod
    def validate_country_code(cls, value: str) -> str:
        """Normalize Adzuna country code to lowercase ISO alpha-2."""
        normalized = value.strip().lower()
        if not normalized.isalpha() or len(normalized) != 2:
            raise ValueError("adzuna_country must be a 2-letter alphabetic country code.")
        return normalized


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
