"""Baseline v1 + v2 PostgreSQL schema (22 application base tables + 2 views).

Revision ID: 0001_baseline_schema
Revises:
Create Date: 2026-12-09

WARNING: `downgrade()` is DESTRUCTIVE and issues `DROP VIEW/TABLE/TYPE ... CASCADE`
across all 22 application tables, 2 views, and 6 PostgreSQL enum types. Never run
baseline downgrade against an operational database.
"""
import os
from pathlib import Path
from typing import Sequence, Union
from alembic import context, op

revision: str = "0001_baseline_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_REPO_ROOT = Path(__file__).resolve().parents[3]

_DOWNGRADE_SQL = """
DROP VIEW IF EXISTS v_course_analytics, v_student_summary CASCADE;
DROP TABLE IF EXISTS
    agent_execution_log,
    semester_forecasts,
    model_evaluation_results,
    early_warning_alerts,
    ensemble_predictions,
    student_engagement_features,
    student_behavioral_features,
    student_academic_features,
    ml_models,
    notifications,
    student_performance_timeseries,
    predictions,
    assignment_submissions,
    assignments,
    attendance,
    academic_records,
    enrollments,
    courses,
    students,
    faculty,
    departments,
    users
CASCADE;
DROP TYPE IF EXISTS notification_type, assignment_status, attendance_status, semester_type, risk_level, user_role CASCADE;
"""


def _resolve_sql_file(rel_path: str) -> Path:
    """Resolve SQL migration scripts across local repository and Docker /app/database layout."""
    candidates = []
    env_db_dir = os.environ.get("SAPFS_DATABASE_DIR")
    if env_db_dir:
        rel_sub = rel_path[len("database/"):] if rel_path.startswith("database/") else rel_path
        candidates.append(Path(env_db_dir) / rel_sub)
    candidates.extend([
        _REPO_ROOT / rel_path,
        Path("/app") / rel_path,
    ])
    for cand in candidates:
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        f"Migration SQL script '{rel_path}' not found in any expected location: "
        + ", ".join(str(c) for c in candidates)
    )


def _exec_sql_file(rel_path: str) -> None:
    sql_path = _resolve_sql_file(rel_path)
    sql_text = sql_path.read_text(encoding="utf-8")
    if context.is_offline_mode():
        op.execute(sql_text)
        return
    conn = op.get_bind().connection
    with conn.cursor() as cur:
        cur.execute(sql_text)


def upgrade() -> None:
    """Create all 22 baseline application tables, 2 views, triggers, and indexes."""
    _exec_sql_file("database/migrations/001_initial_schema.sql")
    _exec_sql_file("database/migrations/v2/002_advanced_features.sql")


def downgrade() -> None:
    """DESTRUCTIVE: Drops all 22 SAPFS tables, 2 views, and custom enum types."""
    if context.is_offline_mode():
        op.execute(_DOWNGRADE_SQL)
        return
    conn = op.get_bind().connection
    with conn.cursor() as cur:
        cur.execute(_DOWNGRADE_SQL)
