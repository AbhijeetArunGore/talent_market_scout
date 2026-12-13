"""LangGraph checkpointer factory and SQLite/PostgreSQL lifecycle management."""

import importlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import aiosqlite
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from talent_scout.config.settings import Settings
from talent_scout.exceptions import ConfigurationError, ExternalServiceError
from talent_scout.observability.logging import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def open_checkpointer(
    settings: Settings,
) -> AsyncIterator[BaseCheckpointSaver[Any]]:
    """Open and yield the configured LangGraph checkpointer with clean teardown."""
    if settings.checkpoint_backend == "memory":
        yield InMemorySaver()
        return

    if settings.checkpoint_backend == "postgres":
        if settings.database_url is None:
            raise ConfigurationError(
                "DATABASE_URL must be configured when checkpoint_backend='postgres'."
            )
        try:
            pg_mod = importlib.import_module("langgraph.checkpoint.postgres.aio")
            saver_cls = pg_mod.AsyncPostgresSaver
        except ImportError as exc:
            raise ConfigurationError(
                "PostgreSQL checkpointer requires 'langgraph-checkpoint-postgres' and 'psycopg'. "
                "Install with: uv sync --extra postgres"
            ) from exc

        conn_str = settings.database_url.get_secret_value().replace(
            "postgresql+psycopg://", "postgresql://"
        )
        async with saver_cls.from_conn_string(conn_str) as saver:
            await saver.setup()
            yield saver
        return

    if settings.checkpoint_backend != "sqlite":
        raise ConfigurationError(f"Unsupported checkpoint backend '{settings.checkpoint_backend}'.")

    db_path = Path(settings.checkpoint_sqlite_path)
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(
            str(db_path),
            timeout=settings.checkpoint_busy_timeout,
        )
    except OSError as exc:
        raise ExternalServiceError(
            "Unable to open SQLite checkpoint database.",
            details={"error_type": type(exc).__name__},
        ) from exc
    except aiosqlite.Error as exc:
        raise ExternalServiceError(
            "SQLite checkpoint connection failed.",
            details={"error_type": type(exc).__name__},
        ) from exc

    try:
        await conn.execute("PRAGMA journal_mode=WAL;")
        await conn.execute(f"PRAGMA busy_timeout={int(settings.checkpoint_busy_timeout * 1000)};")
        saver = AsyncSqliteSaver(
            conn,
            serde=JsonPlusSerializer(allowed_msgpack_modules=True),
        )
        await saver.setup()
        yield saver
    except aiosqlite.Error as exc:
        logger.error("sqlite_checkpointer_error", error_type=type(exc).__name__)
        raise ExternalServiceError(
            "SQLite checkpoint initialization failed.",
            details={"error_type": type(exc).__name__},
        ) from exc
    finally:
        await conn.close()
