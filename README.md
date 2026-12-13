# Talent Market Scout

An evidence-backed AI talent market intelligence platform that analyses real job-posting data to help recruitment and staffing teams understand hiring demand, compensation bands, employer activity, and in-demand skills.

---

## 1. Product Overview

Recruitment and Customer Success teams need accurate, verifiable market intelligence before launching hiring campaigns. **Talent Market Scout** accepts a structured or natural-language hiring request (role, location, seniority, employment type, salary expectations) and produces a **Talent Market Brief** grounded in real job-posting evidence.

Every quantitative figure in a brief—posting volume, employer counts, salary quartiles, and skill frequencies—is computed deterministically in Python from retrieved job advertisements, while the LLM handles request interpretation, clarification, search planning, and narrative synthesis.

## 2. Business Problem

Before launching a recruitment campaign, hiring teams must answer:

- How many relevant jobs are currently advertised in the target market?
- Which employers are actively hiring for similar roles?
- What compensation range is disclosed by employers?
- Which technical skills appear most frequently in job descriptions?
- How competitive or hard to fill is the role, and how should the job title and advertisement be positioned?

## 3. Intended Users

- **Customer Success Managers** advising staffing and enterprise clients on campaign feasibility.
- **Talent Acquisition Leads & Recruiters** calibrating job titles, compensation bands, and must-have skills.
- **Hiring Managers** seeking an evidence-backed view of local market conditions.

## 4. Core Product Capabilities

### Implemented (Phases 1–8 — Foundation, Agent, HITL, Analytics, Reporting, UI, & Durable Persistence)

- Centralized, type-validated configuration via Pydantic Settings (`.env` / environment variables), including `SecretStr`-protected credentials, database pooling/timeouts, Redis cache/rate-limiting, and durable worker lease/retry settings.
- Durable SQLAlchemy 2.x persistence (`research_runs`, `market_reports`, `execution_records`, `audit_events`) with Alembic migrations (`alembic/versions/0001_initial_schema.py`).
- Durable `ResearchWorker` (`src/talent_scout/worker.py`) with `SELECT ... FOR UPDATE SKIP LOCKED` (PostgreSQL) / atomic conditional claiming (SQLite), lease expiry recovery, exponential backoff with jitter, and dead-letter handling.
- Redis caching (`tms:cache:brief:{thread_id}`) and distributed rate limiting (`tms:ratelimit:*`) with configurable fail-closed/fallback policy.
- FastAPI v1 backend (`/health/live`, `/health/ready`, `GET /api/v1/research` paginated history, `POST /api/v1/research`, `GET /api/v1/research/{thread_id}`, `POST /api/v1/research/{thread_id}/approve`, `/report`, `/report/markdown`, `/report/json`) and modular Streamlit workspace (`frontend/`).
- LangGraph `StateGraph` orchestration with `interrupt()` / `Command(resume=...)` HITL approval, SQLite/PostgreSQL checkpointer support, deterministic Market Intelligence Engine (`src/talent_scout/analysis/`), and versioned `MarketBrief` v`1.0.0` reporting (`src/talent_scout/reporting/`).
- Automated unit, graph, HITL, analytics, reporting, persistence, worker, Redis, API, and frontend client tests (Pytest), linting/formatting (Ruff), and strict static type checking (Mypy).

### Planned (Phases 9–10)

- **Phase 9:** Docker Compose, Nginx reverse proxy, GitHub Actions CI/CD, Prometheus, Grafana, OpenTelemetry, and Locust load testing.
- **Phase 10:** Assessment submission package followed by optional Kafka event-streaming and Kubernetes scale-out lab.

## 5. Initial Architecture

See [docs/architecture/system-overview.md](docs/architecture/system-overview.md) and the Mermaid diagrams under `docs/diagrams/`:

- [system-architecture.mmd](docs/diagrams/system-architecture.mmd)
- [agent-workflow.mmd](docs/diagrams/agent-workflow.mmd)
- [data-flow.mmd](docs/diagrams/data-flow.mmd)

Architectural decisions are recorded in [docs/adr/0001-initial-architecture.md](docs/adr/0001-initial-architecture.md).

## 6. Technology Stack

| Layer | Phase 1 (Implemented) | Planned Extensions |
| :--- | :--- | :--- |
| Language | Python 3.12 | — |
| Packaging & Env | `uv`, `hatchling` | Docker, Docker Compose |
| API Framework | FastAPI, Uvicorn | Run-management & SSE/polling routes |
| Validation | Pydantic v2, Pydantic Settings | Structured brief schemas |
| Observability | Structlog | Prometheus, Grafana, OpenTelemetry |
| Quality & Testing | Pytest, Ruff, Mypy, HTTPX | Integration & E2E suites, Locust, CI/CD |
| Agent & LLM | — | LangGraph, LangChain Core, Ollama |
| Job Data | — | Adzuna API |
| Frontend | — | Streamlit |
| Persistence & Cache | — | PostgreSQL, Redis |

## 7. Repository Structure

```text
Talent_Market_Scout/
├── src/
│   └── talent_scout/
│       ├── api/
│       │   └── routes/
│       │       └── health.py
│       ├── config/
│       │   └── settings.py
│       ├── exceptions/
│       │   └── __init__.py
│       ├── models/
│       │   └── health.py
│       ├── observability/
│       │   └── logging.py
│       ├── services/
│       │   └── health.py
│       └── main.py
├── tests/
│   ├── unit/
│   │   ├── test_config.py
│   │   ├── test_health_api.py
│   │   └── test_logging.py
│   └── conftest.py
├── docs/
│   ├── adr/
│   │   └── 0001-initial-architecture.md
│   ├── architecture/
│   │   ├── implementation-roadmap.md
│   │   └── system-overview.md
│   └── diagrams/
│       ├── agent-workflow.mmd
│       ├── data-flow.mmd
│       └── system-architecture.mmd
├── .env.example
├── .gitignore
├── .python-version
├── pyproject.toml
├── uv.lock
└── README.md
```

## 8. Development Setup & Python Environment

Prerequisites:
- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/)

Create the isolated virtual environment and install locked dependencies:

```bash
uv sync --python 3.12
```

## 9. Configuration Instructions

Copy `.env.example` to `.env` for local overrides (never commit `.env`):

```bash
cp .env.example .env
```

The Phase 1 foundation starts without requiring Adzuna credentials, PostgreSQL, Redis, or a running Ollama instance.

## 10. Running the API

Start the FastAPI development server:

```bash
uv run uvicorn talent_scout.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify health endpoints:
- Liveness: `GET http://127.0.0.1:8000/health/live`
- Readiness: `GET http://127.0.0.1:8000/health/ready`
- OpenAPI docs: `GET http://127.0.0.1:8000/docs`

## 11. Executing Tests & Quality Checks

```bash
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy src tests
```

## 12. Current Implementation & Verification Status

| Capability | Status |
| :--- | :--- |
| Phases 1–7 Core (Adzuna/Mock, LangGraph HITL, Analytics, `MarketBrief`, FastAPI, Streamlit) | **Implemented & Tested** (`80 passed, 5 skipped` offline suite; Ruff, format, Mypy passing) |
| Phase 8 PostgreSQL 16 (`alembic upgrade head`, `SKIP LOCKED`, `AsyncPostgresSaver`) & Redis 7 (TTL, Rate-Limit, Fail-Closed) | **Verified in GitHub Actions CI** (`40b0d59`: `8 passed in 2.10s` in `postgres-redis-integration`) |
| Combined API → PostgreSQL → `ResearchWorker` → Redis → Restarted API E2E | **Verified in GitHub Actions CI** (`40b0d59`) |
| Clean `--extra postgres` Dependency Install & `pip-audit` Security Scan | **Verified in GitHub Actions CI** (`40b0d59`; local `.venv` still uses `--no-sync` due to local PyPI DNS timeout) |
| Live External Providers (`Adzuna`, `Ollama`) | **Opt-in** (live tests skipped by default unless credentials/server are configured) |
| Phase 9 (Docker Compose, Nginx, Prometheus, Grafana, OpenTelemetry, Locust) | **Planned** (Next Milestone) |
| Phase 10 (Multi-Tenant Auth, RBAC, Ownership, Backup/DR, Optional Kafka/K8s) | **Planned** |

## 13. Contributing & License

- **Contributing:** See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).
- **Production-Readiness Checklist:** See [docs/operations/production-readiness.md](docs/operations/production-readiness.md).
- **License:** Pending repository owner license selection (no license granted by default).

## 14. Data-Source Policy

- Job advertisements are retrieved exclusively through authorized APIs (Adzuna) with explicit source IDs, URLs, and retrieval timestamps.
- No unauthorized scraping of job boards.
- No fabricated market counts, salaries, or skill statistics. Data gaps (such as snippet-only descriptions or undisclosed salaries) are reported explicitly.

## 15. Security Considerations

- Secrets (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `DATABASE_URL`, `REDIS_URL`) are typed as `SecretStr` and loaded strictly from environment variables.
- Structured logging automatically redacts sensitive key names.
- `.gitignore` excludes `.env`, local databases, caches, logs, and private learning materials.

## 16. Known Limitations

- **Not yet production-ready:** Containerized deployment, reverse proxy/TLS, Prometheus/Grafana/OpenTelemetry observability, Locust load testing (Phase 9), and multi-tenant authentication/RBAC (Phase 10) are not yet implemented.
- **Local environment constraint:** On the local development workstation, PyPI DNS timeouts currently keep `.venv` on `--no-sync` / system-site-packages; clean `--extra postgres` installation and real PostgreSQL/Redis integration are verified via GitHub Actions CI.
- **Security audit coverage note:** `pip-audit` reports zero known vulnerabilities in locked dependencies; local package `talent-market-scout (0.1.0)` is not on PyPI and is excluded from PyPI lookup.
