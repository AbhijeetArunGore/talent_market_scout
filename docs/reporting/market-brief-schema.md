# MarketBrief Schema Contract (`v1.0.0`)

Defined in `src/talent_scout/reporting/schemas.py`. JSON Schema is exportable via `export_market_brief_json_schema()`.

## Sections

- `metadata` (`BriefMetadata`): `report_id`, `schema_version`, `generated_at`, `research_thread_id`, `application_version`, `report_status`, `data_as_of`, `source_attribution`.
- `research_scope` (`BriefResearchScope`): `original_user_query`, `approved_research_plan`, `role_filters`, `locations`, `skills`, `experience_level`, `employment_type`, `applied_exclusions`, `assumptions`.
- `executive_summary` (`BriefExecutiveSummary`): `concise_findings`, `major_market_observations`, `notable_skill_demand`, `material_limitations`, `confidence_summary`, `is_fallback_narrative`.
- `market_overview` (`BriefMarketOverview`): retrieved, unique, duplicate, excluded counts, unique employers, city coverage, recency buckets.
- `skills_intelligence` (`BriefSkillsIntelligence`): taxonomy version, extraction coverage, skill frequencies, pairs, triples.
- `compensation`, `experience`, `geography`, `employers`, `insights`, `confidence`: Reused directly from deterministic Phase 5 `MarketIntelligenceReport` schemas.
- `evidence_appendix` (`list[BriefEvidenceItem]`): Source provider, job ID, employer, title, location, URL, timestamps, truncated snippet, inclusion status.
- `methodology` (`BriefMethodology`) & `generation_audit` (`BriefGenerationAudit`).
