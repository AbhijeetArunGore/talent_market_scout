# Agent State Design

Typed state schema: `AgentState` (`src/talent_scout/agent/state.py`).

## State Fields

| Field | Type | Owner Node(s) | Purpose |
| :--- | :--- | :--- | :--- |
| `request_id` | `str` | Caller / Entrypoint | Correlation ID for logging and report metadata. |
| `user_query` | `str` | Caller / Entrypoint | Original natural-language hiring research request. |
| `request_analysis` | `RequestAnalysis \| None` | `analyze_request` | Structured interpretation and validity flag. |
| `research_plan` | `ResearchPlan \| None` | `plan_research` | Validated research plan with bounded queries. |
| `search_queries` | `list[PlannedSearchQuery]` | `plan_research` | Queries passed to `retrieve_jobs`. |
| `retrieved_jobs` | `list[JobPosting]` | `retrieve_jobs` | Deduplicated canonical postings. |
| `retrieval_provenance` | `list[SearchProvenance]` | `retrieve_jobs` | Per-query counts, timestamps, and status. |
| `extracted_skills` | `list[JobSkillExtraction]` | `extract_skills` | Per-posting skill and experience signals. |
| `market_metrics` | `MarketMetrics \| None` | `analyze_market` | Deterministic Python statistics. |
| `evidence` | `list[EvidenceReference]` | `retrieve_jobs` | Traceable job IDs, titles, companies, and URLs. |
| `report` | `MarketReport \| None` | `generate_report`, `validate_report` | Final validated report. |
| `warnings` | `list[str]` | Multiple | Non-fatal warnings (partial failures, small sample sizes). |
| `errors` | `list[str]` | Multiple | Fatal or rejection messages. |
| `execution_status` | `ExecutionStatus` | Multiple | Explicit terminal or intermediate workflow state. |

## Design Rules

- No API keys, credentials, or `SecretStr` values are ever stored in `AgentState`.
- No unbounded raw LLM message history is accumulated in `AgentState`.
- All fields are Pydantic models or JSON-serializable primitives for Phase 4 checkpointing compatibility.
