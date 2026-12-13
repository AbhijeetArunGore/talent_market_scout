# System Overview

## Executive Summary (Business Perspective)

**Talent Market Scout** helps recruitment and staffing teams evaluate a hiring market before committing budget to a job campaign. Instead of relying on guesswork or generic LLM prose, the platform gathers real job postings, computes verified statistics on demand, compensation, employers, and skills, and produces an evidence-backed **Talent Market Brief** with explicit confidence levels and data limitations.

## Technical Architecture

The system follows a **modular monolith** architecture in Python 3.12, designed for rapid, verifiable delivery of the core agent while maintaining clean boundaries for future persistence, caching, and horizontal scaling.

### Component Boundaries

| Component | Status | Responsibility |
| :--- | :--- | :--- |
| **FastAPI Application (`api/`, `main.py`)** | Implemented (Health) | HTTP boundary, request validation, correlation IDs, error handling, and (later) run management. |
| **Configuration (`config/`)** | Implemented | Typed environment loading via Pydantic Settings with `SecretStr` protection. |
| **Observability (`observability/`)** | Implemented | Structlog JSON/console logging with context propagation and secret redaction. |
| **Services (`services/`)** | Implemented (Health) | Application business logic decoupled from FastAPI route handlers. |
| **Streamlit UI** | Planned (Phase 7) | Interactive request intake, HITL clarification, plan approval, and brief visualization. |
| **LangGraph Agent (`agent/`)** | Planned (Phases 3–4) | `StateGraph` orchestration, Ollama tool-calling, HITL `interrupt()`/`resume`, and checkpointing. |
| **Job Providers (`providers/`)** | Planned (Phase 2) | `BaseJobProvider` interface and `AdzunaJobProvider` with pagination, retries, and deduplication. |
| **Analytics Engine (`analysis/`)** | Planned (Phase 5) | Deterministic Python calculations for demand, employer rankings, salary quartiles, and skills. |
| **PostgreSQL & Redis (`persistence/`)** | Planned (Phase 8) | Durable run/report storage, persistent LangGraph checkpoints, and response caching. |

### Visual Diagrams

- [System Architecture](file:///c:/Users/abhis/Desktop/Talent_Market_Scout/docs/diagrams/system-architecture.mmd)
- [Agent Workflow](file:///c:/Users/abhis/Desktop/Talent_Market_Scout/docs/diagrams/agent-workflow.mmd)
- [Data Flow](file:///c:/Users/abhis/Desktop/Talent_Market_Scout/docs/diagrams/data-flow.mmd)
