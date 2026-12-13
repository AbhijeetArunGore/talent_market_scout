"""Hiring market research request form component."""

from typing import Any

import streamlit as st


def render_research_form(*, disabled: bool = False) -> dict[str, Any] | None:
    """Render the recruiter research intake form and return validated payload on submit."""
    with st.form("new_research_form", clear_on_submit=False):
        st.subheader("Define Hiring Market Scope")
        col1, col2 = st.columns(2)
        with col1:
            job_role = st.text_input(
                "Target Job Role *",
                placeholder="e.g. Applied AI Engineer",
            )
            locations_raw = st.text_input(
                "Target Cities / Locations (comma-separated)",
                placeholder="e.g. Bengaluru, Pune, Hyderabad",
            )
            experience_level = st.selectbox(
                "Experience Level",
                options=["Any", "Entry-level", "Junior", "Mid-level", "Senior"],
            )
        with col2:
            skills_raw = st.text_input(
                "Target Skills (comma-separated)",
                placeholder="e.g. Python, FastAPI, RAG, LangGraph",
            )
            employment_type = st.selectbox(
                "Employment Type",
                options=["Any", "Full-time", "Contract", "Part-time", "Internship"],
            )
            country = st.selectbox("Market Country", options=["in", "gb", "us"], index=0)

        col3, col4 = st.columns(2)
        with col3:
            date_filter_days = st.number_input(
                "Recency Window (days, 0 = all)",
                min_value=0,
                max_value=365,
                value=30,
            )
        with col4:
            max_results = st.number_input(
                "Max Postings to Retrieve",
                min_value=1,
                max_value=250,
                value=50,
            )

        instructions = st.text_area(
            "Additional Research Instructions (optional)",
            placeholder="e.g. Compare Bengaluru vs Pune salary disclosure and skill demand.",
            max_chars=1000,
        )

        submitted = st.form_submit_button(
            "Plan Research (Requires Approval)",
            type="primary",
            disabled=disabled,
        )

    if not submitted:
        return None

    if len(job_role.strip()) < 2:
        st.error("Please enter a target job role (at least 2 characters).")
        return None

    skills = [s.strip() for s in skills_raw.split(",") if s.strip()]
    locations = [loc.strip() for loc in locations_raw.split(",") if loc.strip()]

    payload: dict[str, Any] = {
        "job_role": job_role.strip(),
        "skills": skills,
        "locations": locations,
        "country": country,
        "max_results": int(max_results),
    }
    if experience_level != "Any":
        payload["experience_level"] = experience_level
    if employment_type != "Any":
        payload["employment_type"] = employment_type
    if date_filter_days > 0:
        payload["date_filter_days"] = int(date_filter_days)
    if instructions.strip():
        payload["instructions"] = instructions.strip()
    return payload
