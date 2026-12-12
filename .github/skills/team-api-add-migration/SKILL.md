---
name: team-api-add-migration
description: Migrate a SQLModel table safely
---

# Migrate a SQLModel table safely

1. Confirm the issue and model change. Run uv run alembic upgrade head against a disposable database.
2. Generate the revision with uv run alembic revision --autogenerate -m "change". Inspect SQLite batch operations and preserve existing rows.
3. Exercise upgrade, downgrade by one revision and upgrade again. Run uv run alembic check and the API tests.
