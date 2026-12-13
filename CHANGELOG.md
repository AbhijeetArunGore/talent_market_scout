# Changelog

All notable changes to **Talent Market Scout** are documented here.

## [0.1.0] — Unreleased (Phases 1–8 Baseline)

- **Phase 1:** Project foundation, `uv` packaging, Pydantic Settings, Structlog, FastAPI health endpoints.
- **Phase 2:** `BaseJobProvider`, `AdzunaJobProvider` (pagination, retries, `Retry-After`), `MockJobProvider`, canonical `JobPosting`, deduplication, LangChain `search_jobs` `@tool`.
- **Phase 3:** LangGraph `StateGraph` orchestration, `OllamaLLMClient` (`/api/chat` JSON-schema), `MockLLMClient`, deterministic analytics.
- **Phase 4:** Human-in-the-loop `interrupt()` / `Command(resume=...)` plan approval and durable SQLite checkpointing (`AsyncSqliteSaver`).
- **Phase 5:** Market Intelligence Engine (data quality, currency/period/predicted-isolated compensation quartiles, UTC recency, versioned skill taxonomy, confidence policy, traceable insights).
- **Phase 6:** Versioned `MarketBrief` v`1.0.0` contract, bounded LLM retries, abstention rules, deterministic fallback, and 13-section Markdown/JSON export.
- **Phase 7:** FastAPI v1 research/report endpoints and modular Streamlit recruiter workspace.
- **Phase 8 (Implemented; Postgres/Redis/lockfile closure pending):** SQLAlchemy 2.x models, Alembic migrations, durable `ResearchWorker` (`SKIP LOCKED` + lease recovery), Redis caching & rate limiting, `GET /api/v1/research` paginated history, and `services/health.py` readiness probes.
