"""LangGraph node for deterministic Python validation of the generated MarketReport."""

from typing import Any

from pydantic import ValidationError

from talent_scout.agent.schemas import MarketReport
from talent_scout.agent.state import AgentState


def validate_report_node(state: AgentState) -> dict[str, Any]:
    """Validate report schema integrity, metric consistency, and evidence citations."""
    report = state.get("report")
    postings = state.get("retrieved_jobs") or []
    errors = list(state.get("errors") or [])
    warnings = list(state.get("warnings") or [])

    if report is None:
        errors.append("No report was produced to validate.")
        return {"errors": errors, "execution_status": "failed"}

    try:
        validated = MarketReport.model_validate(report)
    except ValidationError as exc:
        errors.append(f"Report failed Pydantic validation: {exc}")
        return {"errors": errors, "execution_status": "failed"}

    valid_job_ids = {p.id for p in postings}
    if validated.metrics.unique_postings != len(postings):
        errors.append("Report metrics unique_postings does not match retrieved unique postings.")
        return {"errors": errors, "execution_status": "failed"}

    # Verify any cited job_ids in findings/recommendations actually exist in evidence
    for finding in [
        *validated.narrative.emerging_or_notable_signals,
        *validated.narrative.recommendations,
    ]:
        unknown_ids = [jid for jid in finding.supporting_job_ids if jid not in valid_job_ids]
        if unknown_ids:
            errors.append(f"Report finding cites unknown job_id(s): {', '.join(unknown_ids)}")
            return {"errors": errors, "execution_status": "failed"}

    if not validated.evidence_references and postings:
        warnings.append("Report contains no evidence_references despite retrieved postings.")

    return {
        "report": validated,
        "warnings": warnings,
        "execution_status": "completed",
    }
