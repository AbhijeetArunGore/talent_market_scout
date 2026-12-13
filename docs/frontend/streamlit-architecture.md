# Streamlit Frontend Architecture

- **Strict API Boundary:** `frontend/` communicates exclusively with FastAPI over HTTP (`frontend/api_client.py` using `httpx.Client`). It never imports `talent_scout.agent`, `langgraph`, or `talent_scout.analysis`.
- **Modules:**
  - `frontend/config.py`: Loads `FRONTEND_BACKEND_URL`, `API_REQUEST_TIMEOUT`, `FRONTEND_POLL_INTERVAL`, `FRONTEND_POLL_TIMEOUT`.
  - `frontend/api_client.py`: `TalentScoutApiClient` with structured `ApiClientError` handling.
  - `frontend/components/`: Modular UI components (`research_form.py`, `approval_panel.py`, `progress_panel.py`, `report_view.py`, `confidence_panel.py`, `evidence_table.py`, `export_panel.py`).
  - `frontend/app.py`: Recruiter workspace with `New Research`, `Research History`, and `Market Reports` tabs, using `st.session_state` to preserve `active_thread_id` and prevent duplicate submissions.
