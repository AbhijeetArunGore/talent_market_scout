# LangGraph Agent Architecture (Phase 3)

## Overview

The Talent Market Scout agent is orchestrated using `langgraph.graph.StateGraph` (`src/talent_scout/agent/graph.py`). It separates probabilistic language tasks (request understanding, search planning, skill extraction, and narrative synthesis) from deterministic Python operations (deduplication, counting, salary grouping, skill prevalence, and evidence validation).

## Graph Nodes

| Node | Responsibility | Implementation |
| :--- | :--- | :--- |
| `analyze_request` | Validates and parses natural-language request into `RequestAnalysis`. | LLM (`BaseLLMClient`) + Pydantic |
| `plan_research` | Produces a bounded `ResearchPlan` (1–3 `PlannedSearchQuery` items). | LLM + Pydantic |
| `retrieve_jobs` | Executes bounded queries via `BaseJobProvider`, deduplicates, and builds `EvidenceReference` list. | `BaseJobProvider` + Python |
| `extract_skills` | Sanitizes untrusted job descriptions and extracts `BatchSkillExtraction`. | LLM + Python sanitization |
| `analyze_market` | Computes `MarketMetrics` (demand, employers, locations, skill frequencies, separated salary groups). | Deterministic Python |
| `generate_report` | Synthesizes `MarketReportNarrative` grounded strictly in `MarketMetrics`. | LLM + Pydantic |
| `validate_report` | Verifies Pydantic integrity, `unique_postings` consistency, and that all cited `job_id`s exist. | Deterministic Python |

## Conditional Routing

- `route_after_request_analysis`: Routes to `END` with `request_rejected` / `failed` if the query is invalid or LLM fails.
- `route_after_research_planning`: Routes to `END` with `failed` if no search queries are produced.
- `route_after_job_retrieval`: Routes to `END` with `no_jobs_found` or `retrieval_failed` if zero postings are available.
- `route_after_skill_extraction`: Routes to `END` with `failed` if skill extraction fails fatally.
- `route_after_report_generation`: Routes to `END` with `failed` if report synthesis fails.

## Security & Prompt-Injection Defense

Retrieved job titles and descriptions are treated as untrusted external content:
- `_sanitize_untrusted_text` strips non-printable control characters and bounds text length before prompting.
- System prompts explicitly instruct the extraction model to ignore embedded instructions inside job postings.
- `extract_skills` discards any returned `job_id` not present in the retrieved posting set.
- `validate_report` rejects any finding or recommendation citing an unknown `job_id`.
