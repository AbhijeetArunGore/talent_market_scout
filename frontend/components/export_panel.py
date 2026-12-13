"""MarketBrief export panel calling FastAPI export endpoints."""

import streamlit as st

from frontend.api_client import ApiClientError, TalentScoutApiClient


def render_export_panel(client: TalentScoutApiClient, thread_id: str) -> None:
    """Provide Markdown and JSON download buttons backed by FastAPI endpoints."""
    st.subheader("Export Market Brief")
    c1, c2 = st.columns(2)
    with c1:
        try:
            md_content = client.download_markdown(thread_id)
            st.download_button(
                label="Download Markdown (.md)",
                data=md_content,
                file_name=f"market_brief_{thread_id}.md",
                mime="text/markdown",
                use_container_width=True,
            )
        except ApiClientError as exc:
            st.error(f"Markdown export unavailable: {exc.message}")
    with c2:
        try:
            json_content = client.download_json(thread_id)
            st.download_button(
                label="Download JSON (.json)",
                data=json_content,
                file_name=f"market_brief_{thread_id}.json",
                mime="application/json",
                use_container_width=True,
            )
        except ApiClientError as exc:
            st.error(f"JSON export unavailable: {exc.message}")
