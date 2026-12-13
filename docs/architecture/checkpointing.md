# Checkpointing & Persistence (Phase 4)

## Backend Abstraction

`open_checkpointer(settings)` (`src/talent_scout/persistence/checkpointer.py`) isolates checkpoint configuration from the LangGraph workflow:

- **`sqlite` (default):** Uses `aiosqlite` + `langgraph-checkpoint-sqlite` (`AsyncSqliteSaver`) stored at `CHECKPOINT_SQLITE_PATH` (default `data/checkpoints/talent_scout.sqlite`). Enables `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout` for safe local concurrency, creates parent directories automatically, and closes connections cleanly on exit.
- **`memory`:** Uses `InMemorySaver` for isolated unit tests.
- **Future PostgreSQL (Phase 8):** Will plug into `open_checkpointer` without modifying graph nodes or routing.

## Git & Data Hygiene

`.gitignore` excludes `data/`, `*.sqlite`, `*.sqlite-wal`, `*.sqlite-shm`, and `*.db` so checkpoint databases are never committed.

## Retention & Cleanup Policy

Checkpoints are never automatically deleted or overwritten during Phase 4. In production (Phase 8+), completed/rejected checkpoints should be archived or purged on a configurable TTL policy after report persistence.
