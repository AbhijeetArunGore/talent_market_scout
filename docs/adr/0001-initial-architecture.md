# ADR 0001: Initial Architecture and Technology Choices

- **Status:** Accepted
- **Date:** 2026-12-13

## Context

Talent Market Scout must deliver a reliable, evidence-backed AI recruitment intelligence MVP within a 3-day window while providing a clean, extensible architecture for subsequent production engineering (persistence, caching, observability, and scale-out).

## Decisions

1. **Python 3.12 + `uv`:** Python 3.12 provides modern typing ergonomics and broad compatibility across FastAPI, Pydantic v2, LangGraph, and LangChain. `uv` provides fast, deterministic resolution and lockfile reproducibility.
2. **Modular Monolith before Microservices:** Starting with a cleanly separated package structure (`api/`, `services/`, `agent/`, `providers/`, `analysis/`, `persistence/`) avoids premature network boundaries, distributed debugging overhead, and deployment complexity during the 3-day MVP.
3. **FastAPI + Streamlit:** FastAPI serves as the single authoritative backend API and lifecycle boundary. Streamlit (Phase 7) will consume FastAPI rather than embedding agent logic directly, keeping the UI replaceable.
4. **LangGraph `StateGraph` + Ollama:** LangGraph models explicit state transitions, conditional routing, `interrupt()`/`Command(resume=...)` human-in-the-loop pauses, and `Send`-based batching. Ollama provides local, zero-cost-per-token inference with configurable model selection.
5. **Adzuna API behind `BaseJobProvider`:** Adzuna provides structured job search metadata (ID, title, company, salary bounds, `salary_is_predicted`, URL). Wrapping it in an abstract interface isolates vendor specifics and enables deterministic mock providers in tests.
6. **Deterministic Python Analytics:** All numerical calculations (counts, quartiles, percentages, skill frequencies) are computed deterministically in Python rather than by the LLM, preventing hallucinated statistics.
7. **Deferral of Kafka and Kubernetes:** Event streaming and container orchestration are deferred to Phase 10 (post-MVP) so they are introduced only where justified by workload and operational requirements.

## Consequences

- **Positive:** Fast local iteration, testable components without external credentials, clear separation of concerns, and zero-hallucination numerical reporting.
- **Trade-offs:** Initial in-memory checkpointing (`MemorySaver`) is non-durable across restarts until PostgreSQL checkpointing is introduced in Phase 8. Local Ollama model capabilities (tool calling and JSON schema adherence) must be explicitly verified before Phase 3/6 reliance.
