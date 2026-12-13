# Contributing to Talent Market Scout

## Development Workflow

1. Fork or branch from `main` using descriptive branch names (`feat/...`, `fix/...`, `docs/...`, `test/...`).
2. Install dependencies with `uv`:
   ```bash
   uv sync --python 3.12
   ```
3. Follow Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`, `ci:`, `security:`).
4. Never commit `.env`, API keys, local databases (`*.sqlite`, `*.db`), or personal notes.

## Quality Gates

Before opening a pull request, all checks must pass:

```bash
uv run ruff check src tests scripts frontend alembic
uv run ruff format --check src tests scripts frontend alembic
uv run mypy src tests frontend
uv run pytest -v
```
