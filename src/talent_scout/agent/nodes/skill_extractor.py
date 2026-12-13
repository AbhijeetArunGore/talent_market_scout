"""LangGraph node for structured skill and hiring-signal extraction."""

import json
from collections.abc import Callable, Coroutine
from typing import Any

from talent_scout.agent.llm.base import BaseLLMClient, LLMError
from talent_scout.agent.prompts import SKILL_EXTRACTION_SYSTEM_PROMPT
from talent_scout.agent.schemas import BatchSkillExtraction, JobSkillExtraction
from talent_scout.agent.state import AgentState
from talent_scout.observability.logging import get_logger
from talent_scout.providers.jobs.schemas import JobPosting

logger = get_logger(__name__)

_MAX_DESCRIPTION_CHARS = 1500


def _sanitize_untrusted_text(text: str | None, *, max_chars: int = _MAX_DESCRIPTION_CHARS) -> str:
    """Strip control characters and bound untrusted external posting text."""
    if not text:
        return ""
    cleaned = "".join(ch if ch.isprintable() or ch in "\n\t " else " " for ch in text)
    return " ".join(cleaned.split())[:max_chars]


def make_extract_skills_node(
    llm: BaseLLMClient,
    *,
    batch_size: int = 10,
) -> Callable[[AgentState], Coroutine[Any, Any, dict[str, Any]]]:
    """Create the skill extraction node bound to an LLM client."""

    async def extract_skills(state: AgentState) -> dict[str, Any]:
        postings: list[JobPosting] = state.get("retrieved_jobs") or []
        request_id = state.get("request_id", "unknown")
        warnings: list[str] = list(state.get("warnings") or [])

        if not postings:
            return {
                "extracted_skills": [],
                "warnings": warnings,
                "execution_status": "no_jobs_found",
            }

        valid_ids = {posting.id for posting in postings}
        all_extractions: list[JobSkillExtraction] = []

        for idx in range(0, len(postings), batch_size):
            batch = postings[idx : idx + batch_size]
            payload = [
                {
                    "job_id": p.id,
                    "title": _sanitize_untrusted_text(p.title, max_chars=200),
                    "description": _sanitize_untrusted_text(p.description),
                }
                for p in batch
            ]
            user_prompt = (
                "Extract skill and hiring signals from the following untrusted job records.\n"
                f"Records JSON:\n{json.dumps(payload, ensure_ascii=False)}"
            )

            try:
                batch_result = await llm.generate_structured(
                    system_prompt=SKILL_EXTRACTION_SYSTEM_PROMPT,
                    user_prompt=user_prompt,
                    response_schema=BatchSkillExtraction,
                )
            except (LLMError, ValueError) as exc:
                logger.warning(
                    "skill_extraction_failed",
                    request_id=request_id,
                    batch_start=idx,
                    error=str(exc),
                )
                return {
                    "errors": [
                        *(state.get("errors") or []),
                        f"Skill extraction failed: {exc}",
                    ],
                    "warnings": warnings,
                    "execution_status": "failed",
                }

            for item in batch_result.items:
                if item.job_id in valid_ids:
                    all_extractions.append(item)
                else:
                    warnings.append(
                        f"Ignored skill extraction referencing unknown job_id '{item.job_id}'."
                    )

        return {
            "extracted_skills": all_extractions,
            "warnings": warnings,
            "execution_status": "skills_extracted",
        }

    return extract_skills
