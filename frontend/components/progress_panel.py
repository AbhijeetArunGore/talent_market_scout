"""Workflow progress component driven strictly by backend state."""

from typing import Any

import streamlit as st


def render_progress_panel(status_payload: dict[str, Any]) -> None:
    """Render actual backend workflow status without fake progress percentages."""
    wf_status = status_payload.get("workflow_status", "unknown")
    stage = status_payload.get("current_stage", "Unknown stage")

    st.info(f"**Workflow Status:** `{wf_status}` — {stage}")

    warnings = status_payload.get("warnings") or []
    for warn in warnings:
        st.warning(warn)

    safe_error = status_payload.get("safe_error")
    if safe_error:
        st.error(safe_error)
