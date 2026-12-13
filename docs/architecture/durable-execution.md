# Durable Background Execution

`ResearchWorker` (`src/talent_scout/worker.py`) provides **at-least-once** execution with idempotent persistence:

1. `POST /api/v1/research/{thread_id}/approve` enqueues a `pending` `ExecutionRecordModel` in the database (idempotent per active `thread_id`).
2. Workers claim work via `SELECT ... FOR UPDATE SKIP LOCKED` on PostgreSQL (or atomic conditional `UPDATE` on SQLite) and set `lease_expires_at`.
3. Workers resume the exact `thread_id` via `resume_market_research(...)`.
4. `MarketReportModel` is persisted via `upsert_report` **before** `research_runs.lifecycle_status` is marked `completed`.
5. If a worker crashes, its lease expires after `WORKER_LEASE_SECONDS`, allowing another worker to reclaim the execution.

See [durable-execution.mmd](file:///c:/Users/abhis/Desktop/Talent_Market_Scout/docs/diagrams/durable-execution.mmd).
