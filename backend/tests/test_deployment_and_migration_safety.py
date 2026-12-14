"""Regression tests for portable ML path resolution, strict V3 503 enforcement,
DB URL special-character encoding, pool defaults, and Alembic migration safety.
"""
import os
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import Settings, _build_postgres_url
from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.main import app
from app.models.models import Student, UserRole

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"


class _FakeEmptyResult:
    def scalars(self):
        return self

    def all(self):
        return []

    def scalar_one_or_none(self):
        return None


class _StubStudentDB:
    def __init__(self, student: Student):
        self.student = student

    async def get(self, model_cls, obj_id):
        if model_cls is Student and str(obj_id) == str(self.student.id):
            return self.student
        return None

    async def execute(self, *args, **kwargs):
        return _FakeEmptyResult()


def _make_student() -> Student:
    return Student(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        student_id="DEPLOY001",
        first_name="Deploy",
        last_name="Check",
        batch_year=2024,
        current_semester=3,
        cgpa=8.1,
        total_credits=60,
    )


def test_portable_ml_service_resolver_local_docker_and_env_override(tmp_path, monkeypatch):
    import app.api.v2.endpoints.agents as agents_mod

    # 1. No hardcoded ../../../../../ml_service left in agents.py
    agents_src = (BACKEND_DIR / "app" / "api" / "v2" / "endpoints" / "agents.py").read_text(encoding="utf-8")
    assert "../../../../../ml_service" not in agents_src
    assert "../../../../ml_service" not in agents_src

    # 2. Local repo resolution
    monkeypatch.delenv("SAPFS_ML_SERVICE_DIR", raising=False)
    resolved = agents_mod._resolve_ml_service_dir()
    assert resolved is not None
    assert Path(resolved).resolve() == (REPO_ROOT / "ml_service").resolve()

    # 3. Simulated Docker /app/backend + /app/ml_service layout
    docker_app = tmp_path / "app"
    fake_agents_py = docker_app / "backend" / "app" / "api" / "v2" / "endpoints" / "agents.py"
    fake_agents_py.parent.mkdir(parents=True)
    fake_agents_py.write_text("# stub", encoding="utf-8")
    docker_ml = docker_app / "ml_service"
    (docker_ml / "models").mkdir(parents=True)
    (docker_ml / "agent_orchestrator.py").write_text("# stub", encoding="utf-8")

    monkeypatch.setattr(agents_mod, "__file__", str(fake_agents_py))
    docker_resolved = agents_mod._resolve_ml_service_dir()
    assert docker_resolved is not None
    assert Path(docker_resolved).resolve() == docker_ml.resolve()

    # 4. Env var override takes precedence
    custom_ml = tmp_path / "custom_ml"
    custom_ml.mkdir()
    (custom_ml / "agent_orchestrator.py").write_text("# stub", encoding="utf-8")
    monkeypatch.setenv("SAPFS_ML_SERVICE_DIR", str(custom_ml))
    assert Path(agents_mod._resolve_ml_service_dir()).resolve() == custom_ml.resolve()


@pytest.mark.asyncio
async def test_v2_agent_endpoints_return_503_when_ml_dir_or_v3_unavailable(monkeypatch):
    import app.api.v2.endpoints.agents as agents_mod

    student = _make_student()
    faculty_user = SimpleNamespace(id=uuid.uuid4(), role=UserRole.faculty, is_active=True)
    app.dependency_overrides[get_current_user] = lambda: faculty_user
    app.dependency_overrides[get_db] = lambda: _StubStudentDB(student)

    try:
        monkeypatch.setattr(agents_mod, "get_orchestrator", lambda: None)
        monkeypatch.setattr(agents_mod, "_resolve_ml_service_dir", lambda: None)

        async with AsyncClient(app=app, base_url="http://test") as client:
            r_pred = await client.post("/api/v2/agents/predict-v2", json={"student_id": str(student.id)})
            assert r_pred.status_code == 503

            r_eval = await client.get("/api/v2/agents/evaluation")
            assert r_eval.status_code == 503

            r_exp = await client.get("/api/v2/agents/research/export")
            assert r_exp.status_code == 503

            r_fc = await client.get(f"/api/v2/agents/forecast/{student.id}")
            assert r_fc.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_special_char_postgres_password_and_conservative_defaults(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_SYNC_URL", raising=False)

    pw = "P@ss:w/rd#1?%&+"
    user = "sapfs:user"
    cfg = Settings(
        POSTGRES_HOST="db",
        POSTGRES_PORT=5432,
        POSTGRES_USER=user,
        POSTGRES_PASSWORD=pw,
        POSTGRES_DB="sapfs_db",
        _env_file=None,
    )
    async_parsed = make_url(cfg.DATABASE_URL)
    sync_parsed = make_url(cfg.DATABASE_SYNC_URL)
    assert async_parsed.username == user
    assert async_parsed.password == pw
    assert async_parsed.host == "db"
    assert async_parsed.database == "sapfs_db"
    assert sync_parsed.username == user
    assert sync_parsed.password == pw
    assert cfg.DB_POOL_SIZE == 10
    assert cfg.DB_MAX_OVERFLOW == 10
    assert cfg.UVICORN_WORKERS == 1

    direct = _build_postgres_url("psycopg2", user, pw, "localhost", 5432, "testdb")
    assert make_url(direct).password == pw


def test_alembic_untracked_schema_guard_and_offline_sql_generation():
    from app.db import migration_safety

    class _FakeInspector:
        def __init__(self, tables):
            self._tables = tables

        def get_table_names(self, schema="public"):
            return self._tables

    class _FakeConn:
        def __init__(self, tables, version_rows=None):
            self._tables = tables
            self._version_rows = version_rows or []

        def execute(self, stmt, *args, **kwargs):
            return SimpleNamespace(fetchall=lambda: [(v,) for v in self._version_rows])

    orig_inspect = migration_safety.inspect
    known_tables = ["users", "students", "departments"]
    try:
        # 1. Existing app tables without alembic_version -> MUST fail safely
        migration_safety.inspect = lambda conn: _FakeInspector(["users", "students", "departments"])
        with pytest.raises(RuntimeError, match="alembic stamp 0001_baseline_schema"):
            migration_safety.check_untracked_existing_schema(_FakeConn(["users", "students"]), known_tables)

        # 2. Existing app tables with empty alembic_version -> MUST fail safely
        migration_safety.inspect = lambda conn: _FakeInspector(["users", "students", "alembic_version"])
        with pytest.raises(RuntimeError, match="alembic stamp 0001_baseline_schema"):
            migration_safety.check_untracked_existing_schema(_FakeConn(["users", "alembic_version"], []), known_tables)

        # 3. Clean empty database -> passes safely
        migration_safety.inspect = lambda conn: _FakeInspector([])
        migration_safety.check_untracked_existing_schema(_FakeConn([]), known_tables)

        # 4. Already stamped database -> passes safely
        migration_safety.inspect = lambda conn: _FakeInspector(["users", "students", "alembic_version"])
        migration_safety.check_untracked_existing_schema(
            _FakeConn(["users", "alembic_version"], ["0001_baseline_schema"]),
            known_tables,
        )
    finally:
        migration_safety.inspect = orig_inspect

    # 5. Verify Alembic offline SQL generation works without DBAPI connection cursor errors
    alembic_exe = Path(sys.executable).parent / ("alembic.exe" if sys.platform == "win32" else "alembic")
    res_up = subprocess.run(
        [str(alembic_exe), "upgrade", "head", "--sql"],
        cwd=str(BACKEND_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "CREATE TABLE departments" in res_up.stdout
    assert "CREATE TABLE IF NOT EXISTS agent_execution_log" in res_up.stdout
    assert "INSERT INTO alembic_version" in res_up.stdout

    res_down = subprocess.run(
        [str(alembic_exe), "downgrade", "0001_baseline_schema:base", "--sql"],
        cwd=str(BACKEND_DIR),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "DROP TABLE IF EXISTS" in res_down.stdout
