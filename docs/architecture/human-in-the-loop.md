# Human-in-the-Loop (HITL) Approval Gate

## Purpose

Before Talent Market Scout calls external job-provider APIs (Adzuna), a human reviewer must inspect and approve the proposed research scope (`ResearchPlan`). This prevents unintended API quota consumption, misaligned geography/role targeting, or overly broad searches.

## Interrupt Boundary

- `validate_plan` validates the LLM-generated `ResearchPlan` against configured limits (`AGENT_MAX_SEARCH_QUERIES`, `AGENT_MAX_JOBS`) and constructs an `ApprovalRequest` payload.
- `human_approval` calls `langgraph.types.interrupt(payload)` **before** `retrieve_jobs` runs.
- On `start_market_research(...)`, the graph pauses at `human_approval` and returns `execution_status="awaiting_approval"` with the `ApprovalRequest` payload. Zero job-provider requests occur prior to approval.

## Decisions & Validation

`resume_market_research(thread_id, decision, ...)` supplies `Command(resume=decision)` on the same `thread_id`. The `ApprovalDecision` schema enforces three explicit decisions:

1. **`approve`**: Stores `approved_plan` and resumes directly into `retrieve_jobs`.
2. **`edit_and_approve`**: Merges permitted `PlanEdits` (`target_roles`, `target_geography`, `country`, `experience_level`, `employment_type`, `search_queries`, `max_jobs`), re-validates against `ResearchPlan` and configured limits, and resumes into `retrieve_jobs` using the edited plan.
3. **`reject`**: Records `approval_status="rejected"` and optional `reason`, then routes directly to `END` without calling any job provider.

Invalid or missing decisions (or edits exceeding limits) set `approval_status="revision_required"` and re-interrupt at `human_approval` without approving or retrieving jobs.

## Security & Trust Model

- **Local Single-User Assumption:** Phase 4 operates under a local single-user trust model. Thread IDs are validated for safe format (`[a-zA-Z0-9_-]{3,128}`), but multi-tenant ownership/RBAC is deferred to Phase 7/8.
- **Untrusted Inputs:** Human-supplied edits are re-validated through Pydantic schemas and bounded by server-side `Settings` limits.
