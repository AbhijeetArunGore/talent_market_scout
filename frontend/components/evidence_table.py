"""Source job-posting evidence inspection table."""

from typing import Any

import pandas as pd
import streamlit as st


def render_evidence_table(evidence_appendix: list[dict[str, Any]]) -> None:
    """Render source postings with safe URL handling."""
    st.subheader("Source Evidence Appendix")
    if not evidence_appendix:
        st.info("No source job postings were included.")
        return

    rows = []
    for item in evidence_appendix:
        url = item.get("original_url")
        safe_url = url if isinstance(url, str) and url.startswith(("https://", "http://")) else None
        rows.append(
            {
                "Job ID": item.get("canonical_job_id"),
                "Title": item.get("job_title"),
                "Employer": item.get("employer") or "Undisclosed",
                "Location": item.get("location") or "Unspecified",
                "Source": item.get("source_provider"),
                "Created At": item.get("created_at") or "Unknown",
                "Retrieved At": item.get("retrieved_at"),
                "URL": safe_url,
            }
        )

    df = pd.DataFrame(rows)
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "URL": st.column_config.LinkColumn("Source URL"),
        },
    )
