# Database & Cache Security

- Database and Redis URLs are loaded via `SecretStr` from environment variables and never logged.
- Optional TLS (`DB_SSL_MODE`) supported for managed PostgreSQL services.
- All SQL queries use parameterized SQLAlchemy 2.x statements.
- No secrets or raw credentials are stored in `audit_events`, `execution_records`, or Redis keys.
- **Authentication Blocker:** Multi-tenant user authentication and per-thread RBAC are **not yet implemented**; keep deployments private until Phase 9/10 access control is added.
