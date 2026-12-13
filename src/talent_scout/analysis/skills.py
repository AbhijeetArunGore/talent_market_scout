"""Versioned skill taxonomy, alias normalization, and deterministic co-occurrence."""

from collections import Counter, defaultdict
from collections.abc import Sequence
from itertools import combinations

from talent_scout.agent.schemas import (
    JobSkillExtraction,
    SkillCombination,
    SkillFrequency,
)
from talent_scout.analysis.schemas import SkillPairStats, SkillTripleStats

TAXONOMY_VERSION = "1.0.0"

SKILL_ALIASES: dict[str, str] = {
    "python": "Python",
    "python3": "Python",
    "javascript": "JavaScript",
    "js": "JavaScript",
    "typescript": "TypeScript",
    "ts": "TypeScript",
    "java": "Java",
    "fastapi": "FastAPI",
    "fast api": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "react": "React",
    "reactjs": "React",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "mysql": "MySQL",
    "mongodb": "MongoDB",
    "mongo": "MongoDB",
    "redis": "Redis",
    "docker": "Docker",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "GCP",
    "google cloud": "GCP",
    "google cloud platform": "GCP",
    "azure": "Azure",
    "genai": "Generative AI",
    "gen ai": "Generative AI",
    "generative ai": "Generative AI",
    "llm": "LLM",
    "llms": "LLM",
    "large language models": "LLM",
    "large language model": "LLM",
    "langchain": "LangChain",
    "langgraph": "LangGraph",
    "rag": "RAG",
    "retrieval augmented generation": "RAG",
    "retrieval-augmented generation": "RAG",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "scikit-learn": "Scikit-learn",
    "sklearn": "Scikit-learn",
    "sql": "SQL",
    "git": "Git",
    "pytest": "Pytest",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    "kafka": "Kafka",
    "apache kafka": "Kafka",
    "spark": "Apache Spark",
    "apache spark": "Apache Spark",
}


def normalize_skill_name(raw_name: str) -> str:
    """Normalize common skill spelling variants to a canonical label."""
    collapsed = " ".join(raw_name.strip().split())
    if not collapsed:
        return ""
    return SKILL_ALIASES.get(collapsed.lower(), collapsed)


def aggregate_skill_metrics(
    extractions: Sequence[JobSkillExtraction],
    *,
    total_unique_postings: int,
    top_combinations_limit: int = 10,
) -> tuple[list[SkillFrequency], list[SkillCombination]]:
    """Aggregate normalized skills per posting without double-counting within one job."""
    if total_unique_postings <= 0:
        return [], []

    job_sets: dict[str, set[str]] = defaultdict(set)
    mention_counts: Counter[str] = Counter()
    required_jobs: dict[str, set[str]] = defaultdict(set)
    preferred_jobs: dict[str, set[str]] = defaultdict(set)
    categories: dict[str, str] = {}
    per_job_skills: dict[str, set[str]] = defaultdict(set)

    for extraction in extractions:
        job_id = extraction.job_id
        for signal in extraction.skills:
            canonical = normalize_skill_name(signal.name)
            if not canonical:
                continue
            mention_counts[canonical] += 1
            job_sets[canonical].add(job_id)
            per_job_skills[job_id].add(canonical)
            categories.setdefault(canonical, signal.category)
            if signal.requirement_level == "required":
                required_jobs[canonical].add(job_id)
            elif signal.requirement_level == "preferred":
                preferred_jobs[canonical].add(job_id)

    frequencies: list[SkillFrequency] = []
    for skill, supporting_ids in job_sets.items():
        job_count = len(supporting_ids)
        prevalence = round((job_count / total_unique_postings) * 100.0, 2)
        frequencies.append(
            SkillFrequency(
                skill=skill,
                category=categories.get(skill, "other"),
                job_count=job_count,
                mention_count=mention_counts[skill],
                prevalence_pct=prevalence,
                required_count=len(required_jobs[skill]),
                preferred_count=len(preferred_jobs[skill]),
                supporting_job_ids=sorted(supporting_ids),
            )
        )

    frequencies.sort(key=lambda item: (-item.job_count, -item.mention_count, item.skill))

    pair_jobs: dict[tuple[str, str], set[str]] = defaultdict(set)
    for job_id, skill_set in per_job_skills.items():
        for a, b in combinations(sorted(skill_set), 2):
            pair_jobs[(a, b)].add(job_id)

    combinations_list = [
        SkillCombination(
            skills=pair,
            job_count=len(job_ids),
            supporting_job_ids=sorted(job_ids),
        )
        for pair, job_ids in pair_jobs.items()
        if len(job_ids) >= 1
    ]
    combinations_list.sort(key=lambda item: (-item.job_count, item.skills))

    return frequencies, combinations_list[:top_combinations_limit]


def analyze_skill_cooccurrence(
    extractions: Sequence[JobSkillExtraction],
    *,
    total_unique_postings: int,
    limit: int = 10,
) -> tuple[list[SkillPairStats], list[SkillTripleStats]]:
    """Compute skill pairs (with Jaccard similarity) and skill triples deterministically."""
    if total_unique_postings <= 0:
        return [], []

    skill_jobs: dict[str, set[str]] = defaultdict(set)
    per_job_skills: dict[str, set[str]] = defaultdict(set)

    for extraction in extractions:
        for signal in extraction.skills:
            canonical = normalize_skill_name(signal.name)
            if canonical:
                skill_jobs[canonical].add(extraction.job_id)
                per_job_skills[extraction.job_id].add(canonical)

    pair_jobs: dict[tuple[str, str], set[str]] = defaultdict(set)
    triple_jobs: dict[tuple[str, str, str], set[str]] = defaultdict(set)

    for job_id, skill_set in per_job_skills.items():
        ordered = sorted(skill_set)
        for a, b in combinations(ordered, 2):
            pair_jobs[(a, b)].add(job_id)
        for a, b, c in combinations(ordered, 3):
            triple_jobs[(a, b, c)].add(job_id)

    pairs: list[SkillPairStats] = []
    for (a, b), job_ids in pair_jobs.items():
        union_size = len(skill_jobs[a] | skill_jobs[b])
        jaccard = round(len(job_ids) / union_size, 4) if union_size > 0 else 0.0
        pairs.append(
            SkillPairStats(
                skills=(a, b),
                job_count=len(job_ids),
                prevalence_pct=round((len(job_ids) / total_unique_postings) * 100.0, 2),
                jaccard_similarity=jaccard,
                supporting_job_ids=sorted(job_ids),
            )
        )
    pairs.sort(key=lambda item: (-item.job_count, -item.jaccard_similarity, item.skills))

    triples = [
        SkillTripleStats(
            skills=triple,
            job_count=len(job_ids),
            prevalence_pct=round((len(job_ids) / total_unique_postings) * 100.0, 2),
            supporting_job_ids=sorted(job_ids),
        )
        for triple, job_ids in triple_jobs.items()
    ]
    triples.sort(key=lambda item: (-item.job_count, item.skills))

    return pairs[:limit], triples[:limit]
