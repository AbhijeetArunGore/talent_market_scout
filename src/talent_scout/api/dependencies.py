"""FastAPI dependency injection and background task tracking."""

import asyncio
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Request

from talent_scout.agent.llm.base import BaseLLMClient
from talent_scout.agent.llm.mock import MockLLMClient
from talent_scout.agent.llm.ollama import OllamaLLMClient
from talent_scout.agent.schemas import (
    BatchSkillExtraction,
    JobSkillExtraction,
    MarketReportNarrative,
    PlannedSearchQuery,
    RequestAnalysis,
    ResearchPlan,
    SkillSignal,
)
from talent_scout.config.settings import Settings, get_settings
from talent_scout.exceptions import ConfigurationError
from talent_scout.observability.metrics import OperationalMetrics
from talent_scout.persistence.database import DatabaseManager
from talent_scout.persistence.redis_client import RedisManager
from talent_scout.providers.jobs.adzuna import AdzunaJobProvider
from talent_scout.providers.jobs.base import BaseJobProvider
from talent_scout.providers.jobs.mock import MockJobProvider
from talent_scout.reporting.schemas import BriefNarrativeDraft

_DEMO_RECORDS: list[dict[str, Any]] = [
    {
        "id": "demo-101",
        "title": "Applied AI Engineer",
        "description": "Build Python, FastAPI, RAG, and LangGraph services on AWS.",
        "created": "2026-12-10T09:00:00Z",
        "redirect_url": "https://www.adzuna.in/jobs/details/demo-101",
        "salary_min": 1400000,
        "salary_max": 2000000,
        "salary_is_predicted": "0",
        "company": {"display_name": "Demo Cloud Labs"},
        "location": {"display_name": "Bengaluru, Karnataka"},
        "contract_time": "full_time",
        "contract_type": "permanent",
    },
    {
        "id": "demo-102",
        "title": "Junior Python & GenAI Developer",
        "description": "Python, FastAPI, PostgreSQL, Docker, and LLM integration.",
        "created": "2026-12-11T10:30:00Z",
        "redirect_url": "https://www.adzuna.in/jobs/details/demo-102",
        "salary_min": 1000000,
        "salary_max": 1500000,
        "salary_is_predicted": "0",
        "company": {"display_name": "Demo AI Systems"},
        "location": {"display_name": "Pune, Maharashtra"},
        "contract_time": "full_time",
        "contract_type": "permanent",
    },
    {
        "id": "demo-103",
        "title": "AI Platform Engineer",
        "description": "Python, RAG, Kubernetes, and AWS cloud deployment.",
        "created": "2026-12-12T08:15:00Z",
        "redirect_url": "https://www.adzuna.in/jobs/details/demo-103",
        "salary_min": 1600000,
        "salary_max": 2200000,
        "salary_is_predicted": "1",
        "company": {"display_name": "Demo Data Corp"},
        "location": {"display_name": "Hyderabad, Telangana"},
        "contract_time": "full_time",
        "contract_type": "permanent",
    },
]


def _build_demo_mock_llm() -> MockLLMClient:
    llm = MockLLMClient()
    llm.register(
        RequestAnalysis,
        RequestAnalysis(
            is_valid=True,
            target_roles=["Applied AI Engineer"],
            skills_or_technologies=["Python", "FastAPI", "RAG", "LangGraph"],
            target_geography="Bangalore",
            country="in",
            requested_dimensions=["skills", "salary", "geography", "employers"],
        ),
    )
    llm.register(
        ResearchPlan,
        ResearchPlan(
            original_request="Demo research request",
            target_roles=["Applied AI Engineer"],
            target_geography="Bangalore",
            country="in",
            requested_dimensions=["skills", "salary", "geography"],
            search_queries=[
                PlannedSearchQuery(
                    job_title="Applied AI Engineer",
                    location="Bangalore",
                    country="in",
                    keywords=["Python", "FastAPI"],
                    rationale="Primary search query for demo dataset.",
                )
            ],
        ),
    )
    llm.register(
        BatchSkillExtraction,
        BatchSkillExtraction(
            items=[
                JobSkillExtraction(
                    job_id="mock:demo-101",
                    skills=[
                        SkillSignal(
                            name="Python",
                            category="programming_language",
                            requirement_level="required",
                        ),
                        SkillSignal(
                            name="FastAPI", category="framework", requirement_level="required"
                        ),
                        SkillSignal(name="RAG", category="genai_llm", requirement_level="required"),
                        SkillSignal(
                            name="LangGraph", category="genai_llm", requirement_level="required"
                        ),
                        SkillSignal(
                            name="AWS", category="cloud_platform", requirement_level="mentioned"
                        ),
                    ],
                ),
                JobSkillExtraction(
                    job_id="mock:demo-102",
                    skills=[
                        SkillSignal(
                            name="Python",
                            category="programming_language",
                            requirement_level="required",
                        ),
                        SkillSignal(
                            name="FastAPI", category="framework", requirement_level="required"
                        ),
                        SkillSignal(
                            name="PostgreSQL", category="database", requirement_level="required"
                        ),
                        SkillSignal(
                            name="Docker", category="devops_infra", requirement_level="mentioned"
                        ),
                    ],
                ),
                JobSkillExtraction(
                    job_id="mock:demo-103",
                    skills=[
                        SkillSignal(
                            name="Python",
                            category="programming_language",
                            requirement_level="required",
                        ),
                        SkillSignal(name="RAG", category="genai_llm", requirement_level="required"),
                        SkillSignal(
                            name="Kubernetes",
                            category="devops_infra",
                            requirement_level="mentioned",
                        ),
                        SkillSignal(
                            name="AWS", category="cloud_platform", requirement_level="required"
                        ),
                    ],
                ),
            ]
        ),
    )
    llm.register(
        BriefNarrativeDraft,
        BriefNarrativeDraft(
            concise_findings=[
                "Python appears in 100% (3/3) of sampled demo postings.",
                "FastAPI and RAG each appear in 66.67% (2/3) of sampled postings.",
            ],
            major_market_observations=[
                "Postings span Bangalore, Pune, and Hyderabad (1 posting each).",
            ],
            notable_skill_demand="Python, FastAPI, RAG, and AWS lead the sampled postings.",
            material_limitations=[
                "Synthetic demonstration dataset only; does not represent live market volume."
            ],
            confidence_summary=(
                "Limited evidence due to small synthetic demonstration sample (n=3)."
            ),
            cited_job_ids=["mock:demo-101", "mock:demo-102", "mock:demo-103"],
        ),
    )
    llm.register(
        MarketReportNarrative,
        MarketReportNarrative(
            executive_summary=(
                "Analysed 3 synthetic demo postings across Bangalore, Pune, and Hyderabad."
            ),
            research_scope_and_methodology="Demo mode using MockJobProvider.",
            job_market_snapshot="3 unique postings analysed.",
            most_requested_skills_summary="Python (3/3), FastAPI (2/3), RAG (2/3), AWS (2/3).",
            skill_combinations_summary="Python + FastAPI and Python + RAG co-occur.",
            experience_and_hiring_requirements="Full-time permanent roles.",
            salary_insights="2 disclosed INR postings and 1 predicted INR posting.",
            location_and_employer_insights="3 unique employers across 3 cities.",
            data_limitations=["Synthetic demonstration data only."],
        ),
    )
    return llm


class RunTracker:
    """Lightweight in-process tracker for async background research tasks."""

    def __init__(self) -> None:
        self.tasks: dict[str, asyncio.Task[Any]] = {}
        self.created_at: dict[str, datetime] = {}
        self.updated_at: dict[str, datetime] = {}
        self.last_error: dict[str, str] = {}

    def record_created(self, thread_id: str) -> datetime:
        """Record initial creation timestamp for a thread."""
        now = datetime.now(UTC)
        self.created_at.setdefault(thread_id, now)
        self.updated_at[thread_id] = now
        return self.created_at[thread_id]

    def mark_updated(self, thread_id: str) -> datetime:
        """Update last-modified timestamp for a thread."""
        now = datetime.now(UTC)
        self.updated_at[thread_id] = now
        return now

    def is_running(self, thread_id: str) -> bool:
        """Return True if an active background task is still running for thread_id."""
        task = self.tasks.get(thread_id)
        return task is not None and not task.done()

    async def shutdown(self) -> None:
        """Cancel any active background tasks cleanly on application shutdown."""
        pending = [t for t in self.tasks.values() if not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)


def get_app_settings(request: Request) -> Settings:
    """Resolve Settings from app.state or fallback to cached settings."""
    state_settings = getattr(request.app.state, "settings", None)
    if isinstance(state_settings, Settings):
        return state_settings
    return get_settings()


def get_run_tracker(request: Request) -> RunTracker:
    """Resolve app-scoped RunTracker instance."""
    tracker = getattr(request.app.state, "run_tracker", None)
    if isinstance(tracker, RunTracker):
        return tracker
    new_tracker = RunTracker()
    request.app.state.run_tracker = new_tracker
    return new_tracker


def get_db_manager(
    settings: Annotated[Settings, Depends(get_app_settings)],
    request: Request,
) -> DatabaseManager:
    """Resolve app-scoped DatabaseManager instance."""
    db = getattr(request.app.state, "db_manager", None)
    if isinstance(db, DatabaseManager):
        return db
    new_db = DatabaseManager(settings)
    request.app.state.db_manager = new_db
    return new_db


def get_redis_manager(
    settings: Annotated[Settings, Depends(get_app_settings)],
    request: Request,
) -> RedisManager:
    """Resolve app-scoped RedisManager instance."""
    rm = getattr(request.app.state, "redis_manager", None)
    if isinstance(rm, RedisManager):
        return rm
    new_rm = RedisManager(settings, metrics=get_metrics(request))
    request.app.state.redis_manager = new_rm
    return new_rm


def get_metrics(request: Request) -> OperationalMetrics:
    """Resolve app-scoped OperationalMetrics instance."""
    m = getattr(request.app.state, "metrics", None)
    if isinstance(m, OperationalMetrics):
        return m
    new_m = OperationalMetrics()
    request.app.state.metrics = new_m
    return new_m


def get_client_id(request: Request) -> str:
    """Extract caller identifier for rate limiting."""
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def get_job_provider(
    settings: Annotated[Settings, Depends(get_app_settings)],
    request: Request,
) -> BaseJobProvider:
    """Provide configured JobProvider (supports test override via app.state)."""
    override = getattr(request.app.state, "job_provider_override", None)
    if isinstance(override, BaseJobProvider):
        return override
    if settings.api_use_mock_dependencies:
        return MockJobProvider(records=_DEMO_RECORDS, provider_reported_count=3)
    if settings.adzuna_app_id and settings.adzuna_app_key:
        return AdzunaJobProvider.from_settings(settings)
    raise ConfigurationError(
        "Adzuna credentials are not configured. Set ADZUNA_APP_ID/ADZUNA_APP_KEY "
        "or set API_USE_MOCK_DEPENDENCIES=true for local demo mode."
    )


def get_llm_client(
    settings: Annotated[Settings, Depends(get_app_settings)],
    request: Request,
) -> BaseLLMClient:
    """Provide configured LLMClient (supports test override via app.state)."""
    override = getattr(request.app.state, "llm_client_override", None)
    if isinstance(override, BaseLLMClient):
        return override
    if settings.api_use_mock_dependencies:
        return _build_demo_mock_llm()
    return OllamaLLMClient(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        timeout=settings.ollama_timeout,
    )
