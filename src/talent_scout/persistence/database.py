"""Async SQLAlchemy 2.x database engine, pooling, and session management."""

from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from talent_scout.config.settings import Settings
from talent_scout.exceptions import ExternalServiceError
from talent_scout.observability.logging import get_logger

logger = get_logger(__name__)

_DEFAULT_LOCAL_SQLITE_URL = "sqlite+aiosqlite:///data/talent_scout_app.sqlite"


def resolve_database_url(settings: Settings) -> str:
    """Resolve database URL from Settings, defaulting to local SQLite in dev/test."""
    if settings.database_url is not None:
        raw = settings.database_url.get_secret_value().strip()
        if raw:
            return raw
    return _DEFAULT_LOCAL_SQLITE_URL


def create_db_engine(settings: Settings) -> AsyncEngine:
    """Create a configured SQLAlchemy AsyncEngine with pooling and timeouts."""
    url = resolve_database_url(settings)
    is_sqlite = url.startswith("sqlite")

    if is_sqlite:
        # Ensure parent directory exists for file-backed SQLite URLs
        if ":///" in url and ":memory:" not in url:
            file_part = url.split(":///", 1)[1].split("?", 1)[0]
            Path(file_part).parent.mkdir(parents=True, exist_ok=True)
        return create_async_engine(
            url,
            echo=False,
            pool_pre_ping=True,
            connect_args={"timeout": settings.db_pool_timeout},
        )

    connect_args: dict[str, Any] = {
        "connect_timeout": int(settings.db_pool_timeout),
        "options": f"-c statement_timeout={settings.db_statement_timeout_ms}",
    }
    if settings.db_ssl_mode:
        connect_args["sslmode"] = settings.db_ssl_mode

    return create_async_engine(
        url,
        echo=False,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


class DatabaseManager:
    """Manages AsyncEngine and async_sessionmaker lifecycle."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.url = resolve_database_url(settings)
        self.is_sqlite = self.url.startswith("sqlite")
        self.engine: AsyncEngine = create_db_engine(settings)
        self.session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            self.engine,
            expire_on_commit=False,
            class_=AsyncSession,
        )

    async def verify_connectivity(self) -> None:
        """Verify database connectivity with a lightweight SELECT 1 probe."""
        try:
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            logger.error("database_connectivity_failed", error_type=type(exc).__name__)
            raise ExternalServiceError(
                "Application database is unavailable.",
                details={"error_type": type(exc).__name__},
            ) from exc

    async def dispose(self) -> None:
        """Dispose connection pool cleanly on shutdown."""
        await self.engine.dispose()
