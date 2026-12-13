# PostgreSQL LangGraph Checkpointing

`open_checkpointer(settings)` (`src/talent_scout/persistence/checkpointer.py`) supports:
- `sqlite` (`AsyncSqliteSaver`): default for zero-infra local development.
- `postgres` (`AsyncPostgresSaver` via `langgraph-checkpoint-postgres` + `psycopg[binary]`): recommended for multi-worker production deployments.
- `memory` (`InMemorySaver`): isolated unit testing.

Application tables (`research_runs`, `market_reports`, `execution_records`, `audit_events`) and LangGraph checkpoint tables remain logically separated and never share locks across long-running LLM/provider calls.
