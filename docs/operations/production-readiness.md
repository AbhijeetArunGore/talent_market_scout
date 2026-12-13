# Production-Readiness Audit & Prioritized Backlog

> **Current Status:** **NOT PRODUCTION-READY (Phase 8 Verified in CI at `40b0d59`).** Phases 1–8 are implemented and verified in GitHub Actions CI (`80 passed, 5 skipped` offline suite, `8 passed` real PostgreSQL 16 & Redis 7 integration suite including `alembic upgrade head`, and `pip-audit` with `--extra postgres`). Remaining gaps before production deployment are Phase 9 (containerization, Nginx, observability, load testing) and Phase 10 (authentication, RBAC, tenant isolation, DR).

## Verified Phase 8 Foundation (`40b0d59`)

- **PostgreSQL 16 Verification (CI):** `alembic upgrade head` (`0001_initial_schema`), CRUD, uniqueness constraint & rollback, competing-worker `SELECT ... FOR UPDATE SKIP LOCKED`, lease recovery, and `AsyncPostgresSaver` save/reopen/resume.
- **Redis 7 Verification (CI):** `PING`, cache set/get, 1-second per-entry TTL expiration, key invalidation, concurrent rate limiting, and fail-closed `ExternalServiceError` behavior.
- **Durable Worker & Restart E2E (CI):** API instance 1 (`POST /research` + `POST /approve` → `202`) → `ResearchWorker.process_one()` → restarted API instance 2 (`GET /report` → `200`).
- **Local Environment Limitation:** Local `.venv` remains on `--no-sync` / system-site-packages while `pypi.org` DNS times out on the local Wi-Fi network; clean `--extra postgres` installation is verified in CI.

## Prioritized Production-Readiness Backlog

| Priority | Domain | Gap / Requirement | Target Phase |
| :--- | :--- | :--- | :--- |
| **P0** | Auth & Tenant Isolation | User authentication, RBAC, ownership checks on `thread_id` / `MarketBrief`, identity-based rate limiting | Phase 10 |
| **P1** | Deployment & Reverse Proxy | Dockerfiles, Docker Compose, Nginx TLS termination & WebSocket routing, container health checks | Phase 9 |
| **P1** | Observability | Prometheus `/metrics`, Grafana dashboards, OpenTelemetry tracing, worker lease/queue alerts | Phase 9 |
| **P2** | Performance & Load | Locust load testing for API latency, worker throughput, DB pool saturation, and Streamlit WebSocket concurrency | Phase 9 |
| **P2** | Data Protection & DR | DB encryption at rest, managed secret store, backup/restore drills, retention/deletion workflows | Phase 10 |
| **P2** | LLM & Provider Resilience | Live Ollama structured-output benchmarking, optional OpenRouter fallback, live Adzuna India coverage & commercial licensing review | Phase 9–10 |
| **P2** | Local Env Hygiene | Re-run clean `uv sync --extra postgres` locally without system-site-packages once PyPI DNS is healthy | Local Follow-Up |

## Release Quality & Acceptance Checklist

| Capability | Code Complete | Unit Tested | Integration Tested | Security Reviewed | Real Infra Verified |
| :--- | :---: | :---: | :---: | :---: | :---: |
| FastAPI v1 & Health Probes | Yes | Yes | Yes (SQLite + Postgres) | Yes | Yes (CI Postgres 16 + Redis 7) |
| LangGraph HITL & Checkpointing | Yes | Yes | Yes (SQLite + Postgres) | Yes | Yes (CI `AsyncPostgresSaver`) |
| Market Intelligence & `MarketBrief` | Yes | Yes | Yes (Mocked) | Yes | N/A |
| Durable `ResearchWorker` & Leases | Yes | Yes | Yes (SQLite + Postgres) | Yes | Yes (CI `SKIP LOCKED` + E2E) |
| Redis Cache & Rate Limiting | Yes | Yes (`FakeRedis`) | Yes (Redis 7) | Yes | Yes (CI Redis 7) |
| Auth, RBAC & Tenant Isolation | No | No | No | Gap Documented | No |
| Docker, Nginx & Monitoring | No | No | No | No | No |
