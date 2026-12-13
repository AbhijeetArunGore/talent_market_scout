# Asynchronous Research Lifecycle (Phase 7)

1. `POST /api/v1/research` validates `CreateResearchRequest` and invokes `start_market_research` (which runs `analyze_request` -> `plan_research` -> `validate_plan` -> `human_approval` `interrupt()`).
2. The endpoint returns `201 Created` with `thread_id`, `status="awaiting_approval"`, and `approval_request`. Zero external job-provider requests occur.
3. The user reviews and submits `POST /api/v1/research/{thread_id}/approve`:
   - `reject` executes synchronously (0 provider calls) and returns `status="rejected"`.
   - `approve` or `edit_and_approve` schedules `resume_market_research` as an `asyncio.Task` tracked in `app.state.run_tracker` and returns `202 Accepted` (`status="running"`).
4. The client polls `GET /api/v1/research/{thread_id}` at a bounded interval (`FRONTEND_POLL_INTERVAL`) until `workflow_status` settles (`completed`, `no_jobs_found`, `retrieval_failed`, `failed`).
5. `GET /api/v1/research/{thread_id}/report` (plus `/markdown` and `/json`) serves the validated `MarketBrief`.

## MVP Limitation

`RunTracker` tracks active background `asyncio.Task`s in-process; if the API process restarts mid-retrieval, the in-memory task handle is lost, while SQLite checkpoints preserve the thread's persisted state. Durable worker queues (PostgreSQL/Redis) belong to Phase 8.
