# Skill Taxonomy & Co-occurrence

- **Taxonomy Version:** `1.0.0` (`src/talent_scout/analysis/skills.py`).
- **Alias Normalization:** Canonicalizes spelling variants (e.g., `postgres` → `PostgreSQL`, `JS` → `JavaScript`, `Amazon Web Services` → `AWS`, `LLMs` → `LLM`, `GenAI` → `Generative AI`) without merging distinct technologies.
- **Per-Posting Counting:** Each normalized skill is counted at most **once per posting** for `job_count` and `prevalence_pct` (`job_count / unique_postings * 100`), while total occurrences are tracked separately in `mention_count`.
- **Co-occurrence:** Computes deterministic pairs (with `jaccard_similarity = |A ∩ B| / |A ∪ B|`) and triples with supporting `job_id`s. Co-occurrence does not imply causation.
