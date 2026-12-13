# Execution Lifecycle & Recovery

## Service Interface (`src/talent_scout/services/research.py`)

- `start_market_research(query, ...)`: Generates a stable `thread_id`, invokes the compiled graph with `require_approval=True`, and pauses at `human_approval` (`awaiting_approval`).
- `resume_market_research(thread_id, decision, ...)`: Checks `graph.aget_state(config)` first. If the thread is already finalized (`not snapshot.next`), it ignores duplicate resumes without re-running retrieval. Otherwise, it resumes from the SQLite checkpoint via `Command(resume=decision)`.
- `get_market_research_status(thread_id, ...)`: Non-mutating checkpoint inspection returning `awaiting_approval`, `completed`, `rejected`, `failed`, or `not_found`.
- `get_market_research_result(thread_id, ...)`: Returns the validated `MarketReport` only when `execution_status == "completed"`.

## Restart & Idempotency Behaviour

Because `human_approval` contains no external side effects before `interrupt()`, resuming after an application restart only re-enters `human_approval` and continues forward to `retrieve_jobs` -> `extract_skills` -> `analyze_market` -> `generate_report` -> `validate_report`. Duplicate `resume_market_research` calls on an already-completed thread are safely ignored via `snapshot.next` inspection.
