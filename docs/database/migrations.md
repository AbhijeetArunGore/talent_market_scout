# Database Migrations (Alembic)

Production tables are **never** auto-created at application startup. Apply migrations explicitly before starting the API or Worker:

```powershell
# Upgrade to latest schema
uv run alembic upgrade head

# Rollback one revision
uv run alembic downgrade -1
```

- Initial revision: `alembic/versions/0001_initial_schema.py`.
- Supports both PostgreSQL (`postgresql+psycopg://...`) and local SQLite (`sqlite+aiosqlite:///...`).
