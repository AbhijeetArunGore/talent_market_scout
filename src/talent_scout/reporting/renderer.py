"""Deterministic Markdown renderer and JSON exporter for MarketBrief."""

from talent_scout.reporting.schemas import MarketBrief

_MD_ESCAPE_CHARS = ("\\", "`", "*", "_", "[", "]", "<", ">", "|")


def escape_markdown(text: str | None) -> str:
    """Escape Markdown and HTML control characters in untrusted text."""
    if not text:
        return ""
    escaped = " ".join(text.split())
    for ch in _MD_ESCAPE_CHARS:
        escaped = escaped.replace(ch, f"\\{ch}")
    return escaped


def _safe_url(url: str | None) -> str:
    if not url:
        return "N/A"
    cleaned = url.strip()
    if cleaned.startswith(("https://", "http://")):
        return f"[Source]({cleaned})"
    return "N/A"


def export_market_brief_json(brief: MarketBrief) -> str:
    """Serialize a validated MarketBrief to deterministic formatted JSON."""
    return brief.model_dump_json(indent=2)


def render_market_brief_markdown(brief: MarketBrief) -> str:
    """Render a validated MarketBrief into deterministic 13-section Markdown."""
    lines: list[str] = []
    meta = brief.metadata
    scope = brief.research_scope
    exec_sum = brief.executive_summary
    ov = brief.market_overview

    # 1. Title and generation metadata
    lines.extend(
        [
            "# Talent Market Brief",
            "",
            "| Field | Value |",
            "| :--- | :--- |",
            f"| Report ID | `{meta.report_id}` |",
            f"| Schema Version | `{meta.schema_version}` |",
            f"| Report Status | **{meta.report_status}** |",
            f"| Generated At (UTC) | `{meta.generated_at.isoformat()}` |",
            f"| Data As Of (UTC) | `{meta.data_as_of.isoformat()}` |",
            f"| Thread ID | `{meta.research_thread_id or 'N/A'}` |",
            f"| Source Attribution | {escape_markdown(meta.source_attribution)} |",
            "",
        ]
    )

    # 2. Research scope
    role_str = ", ".join(escape_markdown(r) for r in scope.role_filters) or "None"
    loc_str = ", ".join(escape_markdown(loc) for loc in scope.locations) or "Unspecified"
    skill_str = ", ".join(escape_markdown(s) for s in scope.skills) or "Unspecified"
    lines.extend(
        [
            "## 2. Research Scope",
            "",
            f"- **Original Query:** {escape_markdown(scope.original_user_query)}",
            f"- **Role Filters:** {role_str}",
            f"- **Locations:** {loc_str}",
            f"- **Target Skills:** {skill_str}",
            f"- **Experience Level:** {escape_markdown(scope.experience_level) or 'Unspecified'}",
            f"- **Employment Type:** {escape_markdown(scope.employment_type) or 'Unspecified'}",
            "",
        ]
    )

    # 3. Executive summary
    lines.extend(["## 3. Executive Summary", ""])
    if exec_sum.is_fallback_narrative:
        lines.append(
            "> **Note:** Deterministic summary used (LLM narrative skipped or fallback triggered)."
        )
        lines.append("")
    lines.append("**Key Findings:**")
    for item in exec_sum.concise_findings:
        lines.append(f"- {escape_markdown(item)}")
    lines.append("")
    lines.append(f"**Skill Demand:** {escape_markdown(exec_sum.notable_skill_demand)}")
    lines.append("")
    lines.append(f"**Confidence Summary:** {escape_markdown(exec_sum.confidence_summary)}")
    lines.append("")

    # 4. Market overview
    lines.extend(
        [
            "## 4. Market Overview",
            "",
            "| Metric | Value |",
            "| :--- | :--- |",
            f"| Postings Retrieved | {ov.postings_retrieved} |",
            f"| Unique Postings Analysed | {ov.unique_postings_analysed} |",
            f"| Duplicates Removed | {ov.duplicate_count} |",
            f"| Unique Employers | {ov.unique_employers} |",
            "",
        ]
    )

    # 5. Skills demand
    lines.extend(["## 5. Skills Demand", ""])
    skills = brief.skills_intelligence
    lines.append(
        f"Taxonomy v`{skills.taxonomy_version}` | "
        f"Extraction coverage: {skills.extraction_coverage_pct}% | "
        f"Denominator: {ov.unique_postings_analysed} unique postings"
    )
    lines.append("")
    if skills.skills:
        lines.extend(
            [
                "| Skill | Category | Jobs | Prevalence | Required | Preferred |",
                "| :--- | :--- | ---: | ---: | ---: | ---: |",
            ]
        )
        for s in skills.skills:
            lines.append(
                f"| {escape_markdown(s.skill)} | `{s.category}` | {s.job_count} | "
                f"{s.prevalence_pct}% | {s.required_count} | {s.preferred_count} |"
            )
    else:
        lines.append("No normalized skill signals were extracted from the available postings.")
    lines.append("")

    # 6. Skill combinations
    lines.extend(["## 6. Skill Combinations", ""])
    if skills.skill_pairs:
        lines.extend(
            [
                "| Skill Pair | Jobs | Prevalence | Jaccard Similarity |",
                "| :--- | ---: | ---: | ---: |",
            ]
        )
        for pair in skills.skill_pairs:
            label = f"{escape_markdown(pair.skills[0])} + {escape_markdown(pair.skills[1])}"
            lines.append(
                f"| {label} | {pair.job_count} | {pair.prevalence_pct}% "
                f"| {pair.jaccard_similarity} |"
            )
    else:
        lines.append("No recurring skill combinations observed.")
    lines.append("")

    # 7. Compensation
    comp = brief.compensation
    lines.extend(
        [
            "## 7. Compensation",
            "",
            f"- **Valid Salary Postings:** {comp.postings_with_valid_salary}/{comp.total_postings} "
            f"(Observed: {comp.observed_salary_pct}%, Predicted: {comp.predicted_salary_pct}%, "
            f"Missing: {comp.missing_salary_pct}%)",
            "",
        ]
    )
    if comp.groups:
        lines.extend(
            [
                "| Currency | Period | Predicted | Sample (n) | Min | Q1 | Median | Q3 | Max |",
                "| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: |",
            ]
        )
        for g in comp.groups:
            q1_str = f"{g.q1_salary:,.2f}" if g.q1_salary is not None else "N/A"
            q3_str = f"{g.q3_salary:,.2f}" if g.q3_salary is not None else "N/A"
            pred_str = (
                "Yes"
                if g.is_predicted is True
                else ("No" if g.is_predicted is False else "Unknown")
            )
            lines.append(
                f"| `{g.currency}` | `{g.period}` | {pred_str} | {g.sample_size} | "
                f"{g.min_salary:,.2f} | {q1_str} | {g.median_salary:,.2f} | "
                f"{q3_str} | {g.max_salary:,.2f} |"
            )
    else:
        lines.append(
            escape_markdown(
                comp.insufficient_data_reason or "No usable compensation observations available."
            )
        )
    lines.append("")

    # 8. Experience and geography
    exp = brief.experience
    geo = brief.geography
    exp_levels = exp.level_counts or {"unclassified": exp.total_postings}
    emp_types = exp.employment_type_counts or {"unclassified": exp.total_postings}
    city_dist = geo.city_counts or {"unspecified": geo.missing_location_count}
    lines.extend(
        [
            "## 8. Experience and Geography",
            "",
            f"- **Experience Levels:** {exp_levels}",
            f"- **Employment Types:** {emp_types}",
            f"- **City Distribution (n={geo.denominator}):** {city_dist}",
            "",
        ]
    )

    # 9. Employers
    emp = brief.employers
    lines.extend(["## 9. Employers", ""])
    if emp.employer_posting_counts:
        lines.extend(["| Employer | Postings |", "| :--- | ---: |"])
        for name, count in emp.employer_posting_counts.items():
            lines.append(f"| {escape_markdown(name)} | {count} |")
    else:
        lines.append("No employer names were disclosed in the retrieved postings.")
    lines.append("")

    # 10. Evidence-backed insights
    lines.extend(["## 10. Evidence-Backed Insights", ""])
    if brief.insights:
        for ins in brief.insights:
            job_refs = ", ".join(f"`{jid}`" for jid in ins.supporting_job_ids[:5])
            lines.append(
                f"- **[{ins.insight_id}]** {escape_markdown(ins.description)} "
                f"(Denominator: {ins.denominator}; Jobs: {job_refs or 'None'}; "
                f"Limitation: {escape_markdown(ins.confidence_limitation)})"
            )
    else:
        lines.append("No deterministic insights generated due to insufficient evidence.")
    lines.append("")

    # 11. Confidence assessment
    lines.extend(
        [
            "## 11. Confidence Assessment",
            "",
            f"**Overall:** {brief.confidence.overall_label} (`{brief.confidence.overall_score}`)",
            "",
            "| Dimension | Score | Label | Detail |",
            "| :--- | ---: | :--- | :--- |",
        ]
    )
    for dim in brief.confidence.dimensions:
        lines.append(
            f"| `{dim.name}` | {dim.score} | {dim.label} | {escape_markdown(dim.detail)} |"
        )
    lines.append("")

    # 12. Limitations and methodology
    lines.extend(["## 12. Limitations and Methodology", ""])
    for lim in brief.confidence.limitations:
        lines.append(f"- {escape_markdown(lim)}")
    lines.append(f"- **Deduplication:** {escape_markdown(brief.methodology.deduplication_method)}")
    lines.append(f"- **Salary:** {escape_markdown(brief.methodology.salary_methodology)}")
    ref_ts = brief.methodology.recency_reference_timestamp.isoformat()
    lines.append(f"- **Reference Timestamp (UTC):** `{ref_ts}`")
    lines.append("")

    # 13. Source appendix
    lines.extend(["## 13. Source Appendix", ""])
    if brief.evidence_appendix:
        lines.extend(
            [
                "| Job ID | Title | Employer | Location | Retrieved At | URL |",
                "| :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for ev in brief.evidence_appendix:
            lines.append(
                f"| `{ev.canonical_job_id}` | {escape_markdown(ev.job_title)} | "
                f"{escape_markdown(ev.employer) or 'N/A'} | "
                f"{escape_markdown(ev.location) or 'N/A'} | "
                f"`{ev.retrieved_at.isoformat()}` | {_safe_url(ev.original_url)} |"
            )
    else:
        lines.append("No source postings available.")
    lines.append("")

    return "\n".join(lines)
