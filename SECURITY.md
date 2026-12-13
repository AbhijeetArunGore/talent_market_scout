# Security Policy

## Reporting a Vulnerability

Please do **not** open a public GitHub issue for security vulnerabilities. Report suspected vulnerabilities privately to the repository maintainer with reproduction steps and impact details.

## Current Security Posture & Known Gaps

- **Secrets Management:** Credentials (`ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `DATABASE_URL`, `REDIS_URL`) are loaded via Pydantic `SecretStr` from environment variables and redacted in Structlog output.
- **Prompt Injection Defense:** External job descriptions are sanitized and delimited before LLM skill extraction; report findings are validated against retrieved `job_id`s.
- **UI & API Safeguards:** Restricted CORS (`API_ALLOWED_ORIGINS`), 1 MB request-size limits, `thread_id` format validation, and Markdown/URL escaping.
- **Important Production Blocker:** Multi-tenant authentication, RBAC, and per-user thread ownership are **not yet implemented**. Keep deployments private until access control is added.
