"""Human-in-the-loop research plan approval component."""

from typing import Any

import streamlit as st


def render_approval_panel(approval_request: dict[str, Any]) -> dict[str, Any] | None:
    """Display the proposed research plan and capture Approve / Edit / Reject decision."""
    st.warning(
        "Research is paused at the Human-in-the-Loop approval gate. "
        "No external job-provider requests will occur until you approve."
    )
    st.markdown(f"**Thread ID:** `{approval_request.get('thread_id')}`")
    st.markdown(f"**Original Request:** {approval_request.get('original_request')}")

    col1, col2 = st.columns(2)
    with col1:
        st.write("**Proposed Target Roles:**", approval_request.get("proposed_target_roles", []))
        st.write("**Target Locations:**", approval_request.get("target_locations", []))
        st.write("**Skills & Tech:**", approval_request.get("skills_and_technologies", []))
    with col2:
        st.write("**Experience Level:**", approval_request.get("experience_level") or "Unspecified")
        st.write("**Employment Type:**", approval_request.get("employment_type") or "Unspecified")
        st.write("**Max Retrieval Limit:**", approval_request.get("max_job_retrieval_limit"))

    queries = approval_request.get("search_queries", [])
    st.markdown("**Planned Search Queries:**")
    for idx, q in enumerate(queries, start=1):
        st.markdown(
            f"{idx}. `{q.get('job_title')}` | Location: `{q.get('location') or 'Any'}` "
            f"| Country: `{q.get('country')}` | Keywords: `{q.get('keywords', [])}`"
        )

    with st.expander("Edit Plan Before Approving (Optional)"):
        default_title = queries[0].get("job_title", "") if queries else ""
        default_loc = queries[0].get("location") or "" if queries else ""
        edited_title = st.text_input("Edited Primary Job Title", value=default_title)
        edited_loc = st.text_input("Edited Primary Location", value=default_loc)
        edited_max = st.number_input(
            "Edited Max Postings",
            min_value=1,
            max_value=int(approval_request.get("max_job_retrieval_limit") or 100),
            value=int(approval_request.get("max_job_retrieval_limit") or 50),
        )

    reason = st.text_input("Reviewer Note / Reason (optional)", value="")

    c1, c2, c3 = st.columns(3)
    with c1:
        if st.button("Approve & Run", type="primary", use_container_width=True):
            return {"decision": "approve", "reason": reason.strip() or None}
    with c2:
        if st.button("Edit & Approve", use_container_width=True):
            edited_queries = list(queries)
            if edited_queries:
                first = dict(edited_queries[0])
                first["job_title"] = edited_title.strip() or first["job_title"]
                first["location"] = edited_loc.strip() or None
                edited_queries[0] = first
            return {
                "decision": "edit_and_approve",
                "reason": reason.strip() or "Edited by reviewer",
                "edits": {
                    "search_queries": edited_queries,
                    "max_jobs": int(edited_max),
                },
            }
    with c3:
        if st.button("Reject Plan", use_container_width=True):
            return {
                "decision": "reject",
                "reason": reason.strip() or "Rejected by reviewer",
            }
    return None
