"""Confidence dimensions display component."""

from typing import Any

import streamlit as st


def render_confidence_panel(confidence: dict[str, Any]) -> None:
    """Display all six confidence dimensions and limitations transparently."""
    st.subheader("Confidence Assessment")
    overall_label = confidence.get("overall_label", "Unknown")
    overall_score = confidence.get("overall_score", 0.0)
    st.markdown(f"**Overall:** {overall_label} (score: `{overall_score}`)")

    dims = confidence.get("dimensions", [])
    if dims:
        cols = st.columns(3)
        for idx, dim in enumerate(dims):
            with cols[idx % 3]:
                st.metric(
                    label=str(dim.get("name", "")).replace("_", " ").title(),
                    value=f"{dim.get('score', 0.0):.2f}",
                    delta=str(dim.get("label", "")),
                    delta_color="off",
                )
                st.caption(str(dim.get("detail", "")))

    for lim in confidence.get("limitations", []):
        st.caption(f"Limitation: {lim}")
