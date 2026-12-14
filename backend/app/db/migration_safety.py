"""Database schema safety checks shared between Alembic migrations and tests."""
from typing import Iterable
from sqlalchemy import inspect, text


def check_untracked_existing_schema(connection, known_table_names: Iterable[str]) -> None:
    """Abort safely if application tables already exist without Alembic revision tracking.

    Never auto-stamps, resets, downgrades, or modifies an un-versioned existing database.
    """
    inspector = inspect(connection)
    existing_tables = set(inspector.get_table_names(schema="public"))
    app_tables = sorted(existing_tables & set(known_table_names))
    if not app_tables:
        return

    has_alembic_version = "alembic_version" in existing_tables
    versions = []
    if has_alembic_version:
        versions = [
            row[0]
            for row in connection.execute(text("SELECT version_num FROM alembic_version")).fetchall()
            if row[0]
        ]

    if not has_alembic_version or not versions:
        sample = ", ".join(app_tables[:6])
        suffix = "..." if len(app_tables) > 6 else ""
        raise RuntimeError(
            "Existing SAPFS database schema detected without Alembic revision metadata "
            f"({len(app_tables)} application tables present: {sample}{suffix}). "
            "Automatic stamp/migration/reset is blocked to protect operational data. "
            "Adoption steps: (1) Back up the database (pg_dump), "
            "(2) Verify schema parity against database/migrations/001_initial_schema.sql "
            "and database/migrations/v2/002_advanced_features.sql, and "
            "(3) Run `alembic stamp 0001_baseline_schema` manually if parity holds."
        )
