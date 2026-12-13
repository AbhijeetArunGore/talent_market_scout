"""Full MarketBrief dashboard view component."""

from typing import Any

import pandas as pd
import streamlit as st

from frontend.components.confidence_panel import render_confidence_panel
from frontend.components.evidence_table import render_evidence_table


def render_market_brief(brief: dict[str, Any]) -> None:
    """Render all MarketBrief sections honestly with denominators and sample sizes."""
    meta = brief.get("metadata", {})
    overview = brief.get("market_overview", {})
    exec_sum = brief.get("executive_summary", {})
    skills_intel = brief.get("skills_intelligence", {})
    comp = brief.get("compensation", {})
    exp = brief.get("experience", {})
    geo = brief.get("geography", {})
    emp = brief.get("employers", {})

    attribution = str(meta.get("source_attribution", ""))
    if "non-production" in attribution.lower() or "mock" in attribution.lower():
        st.warning(
            "SYNTHETIC DEMONSTRATION DATA: These results come from mock fixtures "
            "and do not represent real hiring market conditions."
        )

    n_unique = int(overview.get("unique_postings_analysed", 0))
    if n_unique < 10:
        st.warning(
            f"Small Sample Notice: Only {n_unique} unique posting(s) analysed. "
            "Interpret percentages and rankings with caution."
        )

    st.markdown(
        f"**Report ID:** `{meta.get('report_id')}` | "
        f"**Status:** `{meta.get('report_status')}` | "
        f"**Schema:** `v{meta.get('schema_version')}` | "
        f"**Data As Of:** `{meta.get('data_as_of')}`"
    )

    # Executive summary
    st.subheader("Executive Summary")
    if exec_sum.get("is_fallback_narrative"):
        st.caption("Deterministic summary used (LLM narrative fallback or skipped).")
    for item in exec_sum.get("concise_findings", []):
        st.markdown(f"- {item}")
    st.markdown(f"**Skill Demand:** {exec_sum.get('notable_skill_demand', '')}")

    # Market overview metrics
    st.subheader("Market Overview")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Retrieved", overview.get("postings_retrieved", 0))
    m2.metric("Unique Analysed", n_unique)
    m3.metric("Duplicates Removed", overview.get("duplicate_count", 0))
    m4.metric("Unique Employers", overview.get("unique_employers", 0))

    # Skills demand
    st.subheader(f"Skills Demand (Denominator: n={n_unique})")
    skills = skills_intel.get("skills", [])
    if skills:
        skill_df = pd.DataFrame(
            [
                {
                    "Skill": s["skill"],
                    "Category": s["category"],
                    "Jobs": s["job_count"],
                    "Prevalence (%)": s["prevalence_pct"],
                    "Required": s["required_count"],
                    "Preferred": s["preferred_count"],
                }
                for s in skills
            ]
        )
        st.bar_chart(skill_df.set_index("Skill")["Jobs"])
        st.dataframe(skill_df, use_container_width=True, hide_index=True)
    else:
        st.info("No normalized skills were extracted.")

    # Compensation
    st.subheader("Compensation Intelligence")
    valid_sal = comp.get("postings_with_valid_salary", 0)
    total_sal = comp.get("total_postings", 0)
    st.caption(
        f"Valid salary postings: {valid_sal}/{total_sal} "
        f"(Observed: {comp.get('observed_salary_pct', 0)}%, "
        f"Predicted: {comp.get('predicted_salary_pct', 0)}%, "
        f"Missing: {comp.get('missing_salary_pct', 100)}%)"
    )
    groups = comp.get("groups", [])
    if groups:
        st.dataframe(pd.DataFrame(groups), use_container_width=True, hide_index=True)
    else:
        st.info(comp.get("insufficient_data_reason") or "No usable salary data.")

    # Experience, Geography, Employers
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Experience & Employment")
        st.json(
            {
                "experience_levels": exp.get("level_counts", {}),
                "employment_types": exp.get("employment_type_counts", {}),
            }
        )
    with c2:
        st.subheader("Geography & Top Employers")
        st.json(
            {
                "cities": geo.get("city_counts", {}),
                "employers": emp.get("employer_posting_counts", {}),
            }
        )

    # Insights
    st.subheader("Evidence-Backed Insights")
    for ins in brief.get("insights", []):
        st.markdown(
            f"- **[{ins.get('insight_id')}]** {ins.get('description')} "
            f"*(n={ins.get('denominator')}; {ins.get('confidence_limitation')})*"
        )

    render_confidence_panel(brief.get("confidence", {}))
    render_evidence_table(brief.get("evidence_appendix", []))
