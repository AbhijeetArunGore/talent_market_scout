# Application Security (Phase 7)

## Implemented Controls

- **Restricted CORS:** `CORSMiddleware` only allows origins in `API_ALLOWED_ORIGINS` (default `["http://localhost:8501", "http://127.0.0.1:8501"]`).
- **Request Size Limits:** Requests exceeding `API_MAX_REQUEST_BYTES` (default 1 MB) return HTTP `413`.
- **Input & Thread ID Validation:** `CreateResearchRequest` and `validate_thread_id` (`^[a-zA-Z0-9_-]{3,128}$`) reject malformed inputs and path traversal attempts.
- **Safe Errors & No Secret Exposure:** Global exception handlers return `ApiErrorResponse` without stack traces, API keys, or SQLite file paths.
- **Safe URL & Markdown Rendering:** Untrusted titles/employers are escaped; URLs are restricted to `http://` and `https://`.

## Remaining Gaps (Planned for Phase 8+)

- **No Authentication / Multi-Tenant Authorization:** Thread IDs alone do not provide access control. **Do not deploy this MVP publicly** until authentication and per-user thread ownership are implemented in Phase 8.
