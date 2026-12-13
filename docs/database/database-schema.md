# Database Schema & Responsibilities

## Component Responsibility Separation

| Component | Authoritative Responsibility |
| :--- | :--- |
| **PostgreSQL** | Durable application data (`research_runs`, `market_reports`, `execution_records`, `audit_events`) |
| **Redis** | Report read cache (`tms:cache:brief:{thread_id}`), distributed rate limiting (`tms:ratelimit:*`) |
| **LangGraph** | Agent workflow state & checkpointing (`AsyncPostgresSaver` or `AsyncSqliteSaver`) |
| **Worker** | Durable background execution (`ResearchWorker`) via `SKIP LOCKED` / lease claiming |
| **FastAPI** | HTTP interface, validation, rate limiting, and durable enqueueing |
| **Streamlit** | Recruiter user interface |

## Tables

1. `research_runs`: `id`, `thread_id` (unique), `request_payload`, `approved_research_plan`, `approval_request`, `approval_status`, `lifecycle_status`, `current_stage`, `created_at`, `updated_at`, `started_at`, `completed_at`, `failure_category`, `safe_failure_message`, `execution_attempt`, `correlation_id`, `warnings`.
2. `market_reports`: `id`, `report_id` (unique), `thread_id` (FK + unique), `schema_version`, `report_status`, `market_brief_json`, `generated_at`, `methodology_version`, `created_at`, `updated_at`.
3. `execution_records`: `id`, `thread_id` (FK), `execution_status`, `attempt_count`, `max_attempts`, `worker_id`, `lease_expires_at`, `next_retry_at`, `decision_payload`, `failure_category`, `last_error`, `created_at`, `updated_at`, `completed_at`.
4. `audit_events`: `id`, `thread_id` (FK), `event_type`, `actor`, `details`, `correlation_id`, `created_at`.

See [database-er.mmd](file:///c:/Users/abhis/Desktop/Talent_Market_Scout/docs/diagrams/database-er.mmd).
