# Implementation Roadmap

## Three-Day MVP Delivery Priority

| Day | Target Phases | Focus |
| :--- | :--- | :--- |
| **Day 1** | Phases 1–4 | Foundation, Adzuna integration, LangGraph `StateGraph`, and HITL `interrupt()`/`resume` |
| **Day 2** | Phases 5–7 | Deterministic market analytics, Pydantic structured reporting, FastAPI & Streamlit UI |
| **Day 3** | Phases 8–10 | Essential persistence/containerization and assessment submission deliverables |

Advanced distributed infrastructure (Apache Kafka, Kubernetes) is explicitly scoped as a **post-submission engineering extension** once the core agent and product are verified.

## Ten-Phase Plan

1. **Phase 1 — Foundation and Repository Architecture:** Project layout, `uv` lockfile, Pydantic Settings, Structlog, Ruff, Mypy, Pytest, minimal FastAPI health endpoints, and baseline documentation. *(Completed)*
2. **Phase 2 — Real Job Data Integration:** `BaseJobProvider`, `AdzunaJobProvider`, India market smoke test, LangChain `@tool`, pagination, retries, normalization, and deduplication.
3. **Phase 3 — LangGraph Agent Architecture:** `StateGraph`, typed state, explicit nodes and conditional edges, Ollama tool binding, and graph visualization.
4. **Phase 4 — Human-in-the-Loop & Checkpointing:** Targeted clarification questions, `interrupt()`, `Command(resume=...)`, same-thread checkpointing, and optional search-plan approval.
5. **Phase 5 — Talent Market Intelligence Engine:** Deterministic demand, employer, recency, skill-alias normalization, currency/period-safe salary quartiles, confidence policy, and `Send`-based parallel batching (>200 postings).
6. **Phase 6 — Structured Reporting & Reliability:** Pydantic `MarketBrief` schemas, JSON-schema-constrained Ollama output, bounded retries, evidence references, and Markdown rendering.
7. **Phase 7 — Backend & Frontend Product:** FastAPI run-management endpoints (`/api/v1/runs`, `/resume`, `/report`) and Streamlit interface communicating via FastAPI.
8. **Phase 8 — Production Hardening:** PostgreSQL persistence, persistent LangGraph checkpoints, Redis caching, rate limits, concurrency controls, and security hardening.
9. **Phase 9 — DevOps, Deployment & Observability:** Dockerfiles, Docker Compose, Nginx reverse proxy, GitHub Actions CI/CD, Prometheus, Grafana, OpenTelemetry, and Locust load testing.
10. **Phase 10 — Submission & Scale-Out Lab:** Assessment deliverables (sample runs, write-up, demo) frozen first, followed by Kafka event-driven extensions and Kubernetes manifests.
