"""Regression tests for legacy V1 PredictionPipeline removal and retraining deprecation.

Verifies:
- Individual (/predict), What-If (/simulate), and Batch (/batch-predict) predictions
  use the validated V3 AgentOrchestrator and return HTTP 503 when V3 is unavailable
  (never falling back silently to legacy V1).
- backend/app/api/endpoints/predictions.py no longer imports or instantiates V1
  PredictionPipeline.
- POST /api/v1/predictions/retrain returns HTTP 410 Gone for Admin, never launches
  subprocess.run, and never modifies model artifacts.
- Unauthenticated, Student, and Faculty requests to POST /api/v1/predictions/retrain
  are rejected with HTTP 401/403.
- Frontend PredictionsPage.jsx and api.js no longer expose misleading retraining controls.
"""
import os
import subprocess
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from app.core.dependencies import get_current_user
from app.core.security import create_access_token
from app.db.database import get_db
from app.main import app
from app.models.models import Student, User, UserRole


REPO_ROOT = Path(__file__).resolve().parents[2]


class _FakeResult:
    def __init__(self, items=None, single=None):
        self._items = items or []
        self._single = single

    def scalars(self):
        return self

    def all(self):
        return self._items

    def scalar_one_or_none(self):
        return self._single


class _PredictionStubDB:
    def __init__(self, student: Student):
        self.student = student
        self.added = []
        self.committed = False

    async def get(self, model_cls, obj_id):
        if model_cls is Student and str(obj_id) == str(self.student.id):
            return self.student
        return None

    async def execute(self, stmt, *args, **kwargs):
        sql_str = str(stmt)
        if "FROM students" in sql_str and "student_performance_timeseries" not in sql_str:
            return _FakeResult(items=[self.student], single=self.student)
        return _FakeResult(items=[], single=None)

    def add(self, obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid.uuid4()
        self.added.append(obj)

    async def commit(self):
        self.committed = True

    async def refresh(self, obj):
        return None


def _make_user(role: UserRole):
    return SimpleNamespace(id=uuid.uuid4(), role=role, is_active=True)


def _make_student():
    return Student(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        student_id="REGV3001",
        first_name="Regression",
        last_name="Student",
        batch_year=2024,
        current_semester=3,
        cgpa=7.9,
        total_credits=60,
    )


def test_operational_prediction_router_has_no_v1_pipeline_reference():
    import ast

    src = (REPO_ROOT / "backend" / "app" / "api" / "endpoints" / "predictions.py").read_text(encoding="utf-8")
    assert "PredictionPipeline" not in src
    assert "app.ml.pipelines" not in src
    assert "ml_training" not in src
    assert "train_models.py" not in src
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            assert node.id not in ("PredictionPipeline", "prediction_pipeline")


def test_frontend_has_no_misleading_retrain_controls():
    page_src = (REPO_ROOT / "frontend" / "src" / "pages" / "PredictionsPage.jsx").read_text(encoding="utf-8")
    api_src = (REPO_ROOT / "frontend" / "src" / "services" / "api.js").read_text(encoding="utf-8")
    assert "Retrain Models" not in page_src
    assert "handleRetrain" not in page_src
    assert "predictionsAPI.retrain" not in page_src
    assert "/predictions/retrain" not in api_src
    assert "retrain:" not in api_src


@pytest.mark.asyncio
async def test_retrain_endpoint_returns_410_for_admin_and_never_spawns_subprocess(monkeypatch):
    def _forbidden_subprocess(*args, **kwargs):
        raise AssertionError("subprocess.run must never be invoked by /predictions/retrain")

    monkeypatch.setattr(subprocess, "run", _forbidden_subprocess)
    admin_user = _make_user(UserRole.admin)
    app.dependency_overrides[get_current_user] = lambda: admin_user

    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            resp = await client.post("/api/v1/predictions/retrain")
        assert resp.status_code == 410
        detail = resp.json()["detail"].lower()
        assert "deprecated" in detail
        assert "offline" in detail
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_retrain_endpoint_rejects_unauthenticated_student_and_faculty():
    # 1. Unauthenticated caller (no Bearer token)
    app.dependency_overrides.clear()
    async with AsyncClient(app=app, base_url="http://test") as client:
        unauth_resp = await client.post("/api/v1/predictions/retrain")
    assert unauth_resp.status_code in (401, 403)

    # 2. Student & Faculty JWTs resolved through get_current_user -> require_admin
    for role in (UserRole.student, UserRole.faculty):
        uid = uuid.uuid4()
        user_obj = User(
            id=uid,
            email=f"{role.value}.test@sapfs.edu",
            hashed_password="x",
            role=role,
            is_active=True,
        )

        class _AuthDB:
            async def execute(self, *args, **kwargs):
                return _FakeResult(single=user_obj)

        app.dependency_overrides[get_db] = lambda: _AuthDB()
        token = create_access_token({"sub": str(uid), "role": role.value})
        try:
            async with AsyncClient(app=app, base_url="http://test") as client:
                resp = await client.post(
                    "/api/v1/predictions/retrain",
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert resp.status_code == 403
        finally:
            app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_v3_endpoints_use_orchestrator_and_fail_503_when_unavailable(monkeypatch):
    import app.api.v2.endpoints.agents as agents_mod

    student = _make_student()
    stub_db = _PredictionStubDB(student)
    faculty_user = _make_user(UserRole.faculty)
    app.dependency_overrides[get_current_user] = lambda: faculty_user
    app.dependency_overrides[get_db] = lambda: stub_db

    try:
        # Part A: Live V3 orchestrator produces v3.0-Stacking across /predict, /simulate, /batch-predict
        async with AsyncClient(app=app, base_url="http://test") as client:
            r_pred = await client.post(
                "/api/v1/predictions/predict",
                json={"student_id": str(student.id), "prediction_type": "next_sem_sgpa"},
            )
            assert r_pred.status_code == 200
            assert r_pred.json()["model_version"] == "v3.0-Stacking"

            r_sim = await client.post(
                "/api/v1/predictions/simulate",
                json={
                    "current_gpa": 7.5,
                    "target_attendance": 88.0,
                    "target_assignment_rate": 0.9,
                    "target_backlogs": 0,
                },
            )
            assert r_sim.status_code == 200
            assert r_sim.json()["model_version"] == "v3.0-Stacking"

            r_batch = await client.get("/api/v1/predictions/batch-predict?limit=1")
            assert r_batch.status_code == 200
            assert r_batch.json()["model_version"] == "v3.0-Stacking"

        # Part B: Unavailable V3 orchestrator returns HTTP 503 instead of falling back to V1
        monkeypatch.setattr(agents_mod, "get_orchestrator", lambda: None)
        async with AsyncClient(app=app, base_url="http://test") as client:
            r_pred_503 = await client.post(
                "/api/v1/predictions/predict",
                json={"student_id": str(student.id), "prediction_type": "next_sem_sgpa"},
            )
            assert r_pred_503.status_code == 503

            r_sim_503 = await client.post(
                "/api/v1/predictions/simulate",
                json={
                    "current_gpa": 7.5,
                    "target_attendance": 88.0,
                    "target_assignment_rate": 0.9,
                    "target_backlogs": 0,
                },
            )
            assert r_sim_503.status_code == 503

            r_batch_503 = await client.get("/api/v1/predictions/batch-predict?limit=1")
            assert r_batch_503.status_code == 503
    finally:
        app.dependency_overrides.clear()
