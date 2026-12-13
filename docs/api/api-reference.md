# FastAPI v1 API Reference

Base URL (local): `http://127.0.0.1:8000` (OpenAPI docs at `/docs`).

## Endpoints

| Method | Path | Purpose | Status Codes |
| :--- | :--- | :--- | :--- |
| `GET` | `/health/live` | Process liveness check | `200` |
| `GET` | `/health/ready` | Readiness & SQLite checkpointer verification | `200` |
| `POST` | `/api/v1/research` | Create research thread, plan queries, pause at HITL gate | `201`, `422`, `502` |
| `GET` | `/api/v1/research/{thread_id}` | Poll safe workflow status & pending approval request | `200`, `404`, `422` |
| `POST` | `/api/v1/research/{thread_id}/approve` | Submit `approve`, `edit_and_approve`, or `reject` | `202`, `404`, `409`, `422` |
| `GET` | `/api/v1/research/{thread_id}/report` | Retrieve validated `MarketBrief` JSON payload | `200`, `404`, `409`, `422` |
| `GET` | `/api/v1/research/{thread_id}/report/markdown` | Download deterministic Markdown brief | `200`, `404`, `409`, `422` |
| `GET` | `/api/v1/research/{thread_id}/report/json` | Download validated JSON brief | `200`, `404`, `409`, `422` |

## Error Schema (`ApiErrorResponse`)

All errors return `{code, message, correlation_id, details, field_errors, retryable}` without stack traces, secrets, or internal filesystem paths.
