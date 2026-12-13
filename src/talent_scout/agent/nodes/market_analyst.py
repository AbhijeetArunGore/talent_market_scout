"""LangGraph node for deterministic Python market analytics."""

from typing import Any

from talent_scout.agent.state import AgentState
from talent_scout.analysis.market import compute_market_metrics
from talent_scout.analysis.pipeline import run_intelligence_pipeline


def analyze_market_node(state: AgentState) -> dict[str, Any]:
    """Compute quantitative market metrics and Phase 5 intelligence deterministically."""
    postings = state.get("retrieved_jobs") or []
    extractions = state.get("extracted_skills") or []
    provenance_list = state.get("retrieval_provenance") or []

    total_retrieved = sum(p.retrieved_count for p in provenance_list) or len(postings)
    invalid_records = sum(p.invalid_count for p in provenance_list)

    metrics = compute_market_metrics(
        postings,
        extractions,
        total_retrieved_postings=total_retrieved,
    )
    intelligence = run_intelligence_pipeline(
        postings,
        extractions,
        total_retrieved_postings=total_retrieved,
        invalid_record_count=invalid_records,
    )

    warnings = list(state.get("warnings") or [])
    if metrics.salary_sample_size == 0:
        warnings.append(
            "No valid salary observations with currency were present in retrieved postings."
        )
    elif metrics.salary_sample_size < 5:
        warnings.append(
            "Salary statistics are based on a small sample "
            f"({metrics.salary_sample_size} posting(s))."
        )

    return {
        "market_metrics": metrics,
        "intelligence_report": intelligence,
        "warnings": warnings,
        "execution_status": "analyzed",
    }
