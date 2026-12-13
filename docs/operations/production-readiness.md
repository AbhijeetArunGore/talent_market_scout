# Production-Readiness Audit & Prioritized Backlog

> **Current Status:** **NOT PRODUCTION-READY.** Phases 1–8 are implemented and verified with 80 passing tests (SQLite, `FakeRedis`, `MockJobProvider`, `MockLLMClient`). Real PostgreSQL, real Redis, clean `uv.lock` resolution, and multi-tenant authentication remain open blockers.

## Prioritized Production-Readiness Backlog

| Priority | Domain | Gap / Requirement | Target Phase |
| :--- | :--- | :--- | :--- |
| **P0** | Dependency Reproducibility | Resolve `uv lock` & `uv sync --extra postgres` in clean `.venv` without `include-system-site-packages` | Phase 8 Closure |
| **P0** | Infrastructure Verification | Verify Alembic, `SKIP LOCKED`, `AsyncPostgresSaver`, and Redis rate-limiting/TTL against real PostgreSQL 16 & Redis 7 | Phase 8 Closure |
| **P0** | Auth & Tenant Isolation | User authentication, RBAC, ownership checks on `thread_id` / `MarketBrief`, identity-based rate limiting | Phase 10 |
| **P1** | Deployment & Reverse Proxy | Dockerfiles, Docker Compose, Nginx TLS termination, migration lifecycle, container health checks | Phase 9 |
| **P1** | Observability | Prometheus `/metrics`, Grafana dashboards, OpenTelemetry tracing, worker lease/queue alerts | Phase 9 |
| **P2** | Data Protection & DR | DB encryption at rest, managed secret store, backup/restore drills, retention/deletion workflows | Phase 10 |
| **P2** | LLM & Provider Resilience | Live Ollama structured-output benchmarking, optional OpenRouter fallback, live Adzuna India coverage & commercial licensing review | Phase 9–10 |
| **P2** | Performance & Load | Locust load testing for API latency, worker throughput, DB pool saturation, and Streamlit WebSocket concurrency | Phase 9 |

## Release Quality & Acceptance Checklist

| Capability | Code Complete | Unit Tested | Integration Tested | Security Reviewed | Real Infra Verified |
| :--- | :---: | :---: | :---: | :---: | :---: |
| FastAPI v1 & Health Probes | Yes | Yes | Yes (SQLite) | Yes | Pending |
| LangGraph HITL & Checkpointing | Yes | Yes | Yes (SQLite) | Yes | Pending (Postgres) |
| Market Intelligence & `MarketBrief` | Yes | Yes | Yes (Mocked) | Yes | N/A |
| Durable `ResearchWorker` & Leases | Yes | Yes | Yes (SQLite) | Yes | Pending (Postgres) |
| Redis Cache & Rate Limiting | Yes | Yes (`FakeRedis`) | Pending | Yes | Pending (Redis) |
| Auth, RBAC & Tenant Isolation | No | No | No | Gap Documented | No |
| Docker, Nginx & Monitoring | No | No | No | No | No |
