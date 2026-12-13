# User Guide & Local Startup

## 1. Install Dependencies

```powershell
uv sync --python 3.12
```

## 2. Configure Environment

Copy `.env.example` to `.env`:
- For live mode: set `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, and ensure Ollama is running (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`).
- For offline/demo mode (synthetic fixtures): set `API_USE_MOCK_DEPENDENCIES=true`.

## 3. Start FastAPI Backend

```powershell
uv run uvicorn talent_scout.main:app --host 127.0.0.1 --port 8000
```

## 4. Start Streamlit Frontend (in a second terminal)

```powershell
uv run streamlit run frontend/app.py --server.port 8501
```

## 5. Recruiter Journey

1. Open `http://localhost:8501` and verify the sidebar shows `Backend: ready`.
2. Fill in **Target Job Role**, **Skills**, **Locations**, and click **Plan Research (Requires Approval)**.
3. Review the proposed search queries in the **Approval Panel**, optionally edit them, and click **Approve & Run** (or **Reject Plan**).
4. Watch real backend status until `completed`, then inspect the **MarketBrief**, **Confidence Assessment**, **Source Evidence Appendix**, and download **Markdown** or **JSON**.
