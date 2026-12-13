"""LangGraph node for retrieving, validating, and deduplicating job postings."""

from collections.abc import Callable, Coroutine
from typing import Any

from talent_scout.agent.schemas import EvidenceReference
from talent_scout.agent.state import AgentState
from talent_scout.observability.logging import get_logger
from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.providers.jobs.exceptions import JobProviderError
from talent_scout.providers.jobs.normalization import deduplicate_postings
from talent_scout.providers.jobs.schemas import (
    JobPosting,
    JobSearchQuery,
    SearchProvenance,
)

logger = get_logger(__name__)


def make_retrieve_jobs_node(
    provider: BaseJobProvider,
    *,
    max_jobs: int = 100,
    results_per_page: int = 50,
    max_pages_per_query: int = 2,
) -> Callable[[AgentState], Coroutine[Any, Any, dict[str, Any]]]:
    """Create the job retrieval node bound to a BaseJobProvider."""

    async def retrieve_jobs(state: AgentState) -> dict[str, Any]:
        planned_queries = state.get("search_queries") or []
        effective_max_jobs = state.get("max_jobs_override") or max_jobs
        request_id = state.get("request_id", "unknown")

        if not planned_queries:
            return {
                "errors": ["No search queries were planned for retrieval."],
                "execution_status": "retrieval_failed",
            }

        collected: list[JobPosting] = []
        provenance_list: list[SearchProvenance] = []
        warnings: list[str] = list(state.get("warnings") or [])
        errors: list[str] = list(state.get("errors") or [])
        successful_queries = 0

        for planned in planned_queries:
            if len(collected) >= effective_max_jobs:
                break

            query = JobSearchQuery(
                job_title=planned.job_title,
                location=planned.location,
                country=planned.country,
                keywords=planned.keywords,
                page=1,
                results_per_page=min(results_per_page, effective_max_jobs),
            )
            try:
                result = await provider.search_jobs(query, max_pages=max_pages_per_query)
                successful_queries += 1
                collected.extend(result.postings)
                provenance_list.append(result.provenance)
                warnings.extend(result.warnings)
            except JobProviderError as exc:
                logger.warning(
                    "job_query_failed",
                    request_id=request_id,
                    job_title=planned.job_title,
                    error=exc.message,
                )
                warnings.append(f"Search query '{planned.job_title}' failed: {exc.message}")

        if successful_queries == 0:
            errors.append("All job retrieval queries failed.")
            return {
                "retrieval_provenance": provenance_list,
                "warnings": warnings,
                "errors": errors,
                "execution_status": "retrieval_failed",
            }

        unique_postings = deduplicate_postings(collected)[:effective_max_jobs]
        if not unique_postings:
            return {
                "retrieved_jobs": [],
                "retrieval_provenance": provenance_list,
                "evidence": [],
                "warnings": warnings,
                "errors": errors,
                "execution_status": "no_jobs_found",
            }

        evidence = [
            EvidenceReference(
                job_id=posting.id,
                title=posting.title,
                company=posting.company,
                location=posting.location,
                source_url=str(posting.source_url) if posting.source_url else None,
            )
            for posting in unique_postings
        ]

        return {
            "retrieved_jobs": unique_postings,
            "retrieval_provenance": provenance_list,
            "evidence": evidence,
            "warnings": warnings,
            "errors": errors,
            "execution_status": "retrieved",
        }

    return retrieve_jobs
