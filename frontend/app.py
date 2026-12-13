"""Talent Market Scout — Streamlit Recruiter Workspace."""

import time
from typing import Any

import streamlit as st

from frontend.api_client import ApiClientError, TalentScoutApiClient
from frontend.components.approval_panel import render_approval_panel
from frontend.components.export_panel import render_export_panel
from frontend.components.progress_panel import render_progress_panel
from frontend.components.report_view import render_market_brief
from frontend.components.research_form import render_research_form
from frontend.config import FrontendConfig

st.set_page_config(
    page_title="Talent Market Scout",
    page_icon="🔍",
    layout="wide",
)


def _init_session_state() -> None:
    if "active_thread_id" not in st.session_state:
        st.session_state.active_thread_id = None
    if "thread_history" not in st.session_state:
        st.session_state.thread_history = []
    if "submitting" not in st.session_state:
        st.session_state.submitting = False


def _record_thread(thread_id: str, role: str, status: str) -> None:
    history: list[dict[str, str]] = st.session_state.thread_history
    for entry in history:
        if entry["thread_id"] == thread_id:
            entry["status"] = status
            return
    history.insert(0, {"thread_id": thread_id, "role": role, "status": status})


def main() -> None:
    """Render the Talent Market Scout application."""
    _init_session_state()
    cfg = FrontendConfig.from_env()
    client = TalentScoutApiClient(base_url=cfg.backend_url, timeout=cfg.request_timeout)

    st.title("Talent Market Scout")
    st.caption("Evidence-backed talent market intelligence with human-in-the-loop plan approval.")

    with st.sidebar:
        st.header("System Status")
        try:
            health = client.check_health()
            st.success(f"Backend: {health.get('status', 'ready')}")
        except ApiClientError as exc:
            st.error(f"Backend unavailable: {exc.message}")

        st.markdown("---")
        st.subheader("Active Thread")
        active_id = st.session_state.active_thread_id
        st.code(active_id or "None", language="text")

    tab_new, tab_history, tab_reports = st.tabs(
        ["New Research", "Research History", "Market Reports"]
    )

    with tab_new:
        payload = render_research_form(disabled=st.session_state.submitting)
        if payload is not None:
            st.session_state.submitting = True
            try:
                with st.spinner("Planning research and preparing approval gate..."):
                    created = client.create_research(payload)
                tid = str(created["thread_id"])
                st.session_state.active_thread_id = tid
                _record_thread(tid, payload["job_role"], str(created["status"]))
                st.success(f"Research thread `{tid}` created.")
            except ApiClientError as exc:
                st.error(f"Failed to start research: {exc.message}")
            finally:
                st.session_state.submitting = False

        active_tid: str | None = st.session_state.active_thread_id
        if active_tid:
            st.markdown("---")
            try:
                status_data = client.get_status(active_tid)
                _record_thread(active_tid, "", str(status_data.get("workflow_status")))
                render_progress_panel(status_data)

                if status_data.get("approval_required") and status_data.get("approval_request"):
                    decision = render_approval_panel(status_data["approval_request"])
                    if decision is not None:
                        with st.spinner("Submitting human decision..."):
                            client.approve_plan(active_tid, decision)

                        if decision["decision"] != "reject":
                            deadline = time.monotonic() + cfg.poll_timeout
                            while time.monotonic() < deadline:
                                current = client.get_status(active_tid)
                                if current.get("workflow_status") != "running":
                                    break
                                time.sleep(cfg.poll_interval)
                        st.rerun()

                elif status_data.get("workflow_status") == "running":
                    if st.button("Refresh Status"):
                        st.rerun()

                elif status_data.get("has_report"):
                    report_resp = client.get_report(active_tid)
                    render_market_brief(report_resp["market_brief"])
                    render_export_panel(client, active_tid)
            except ApiClientError as exc:
                st.error(f"Error inspecting thread `{active_tid}`: {exc.message}")

    with tab_history:
        st.subheader("Session Research Threads")
        history: list[dict[str, str]] = st.session_state.thread_history
        if not history:
            st.info("No research threads started in this session yet.")
        else:
            for item in history:
                col_a, col_b, col_c = st.columns([3, 2, 1])
                col_a.code(item["thread_id"])
                col_b.write(f"{item.get('role', '')} — `{item['status']}`")
                if col_c.button("Open", key=f"open_{item['thread_id']}"):
                    st.session_state.active_thread_id = item["thread_id"]
                    st.rerun()

    with tab_reports:
        st.subheader("Inspect Report by Thread ID")
        lookup_tid = st.text_input(
            "Thread ID",
            value=st.session_state.active_thread_id or "",
        )
        if st.button("Load Report") and lookup_tid.strip():
            try:
                loaded_report_resp: dict[str, Any] = client.get_report(lookup_tid.strip())
                render_market_brief(loaded_report_resp["market_brief"])
                render_export_panel(client, lookup_tid.strip())
            except ApiClientError as exc:
                st.error(f"Could not load report: {exc.message}")


if __name__ == "__main__":
    main()
