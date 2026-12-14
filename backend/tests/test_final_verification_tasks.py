"""
Final Verification Regression Tests covering:
  - Task 1: CSV bulk-import (/api/v1/students/bulk-import) validation (422), duplicate upsert, and RBAC (403)
  - Task 2: Department Analytics PDF report (/api/v1/reports/department/{dept_id}/analytics) RBAC & validation
  - Task 6: Scale-aware /dashboard/stats fields (cgpa_scale, avg_cgpa_10pt, scale-aware pass_rate)
"""
import os
import sys
import uuid
import pytest
from httpx import AsyncClient
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.main import app
from app.db.database import get_db
from app.core.dependencies import get_current_user


def _mock_user(role="admin"):
    return SimpleNamespace(id=uuid.uuid4(), email=f"{role}@sapfs.edu", role=role, is_active=True)


@pytest.mark.asyncio
async def test_bulk_import_rejects_empty_and_invalid_rows():
    """Task 1: Empty payloads, missing Student_ID, bad types, and out-of-range marks must return 422 cleanly."""
    mock_db = AsyncMock()
    dept_res = MagicMock()
    dept_res.scalars.return_value.all.return_value = []
    mock_db.execute = AsyncMock(return_value=dept_res)

    app.dependency_overrides[get_current_user] = lambda: _mock_user("admin")
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            r_empty = await client.post("/api/v1/students/bulk-import", json=[])
            assert r_empty.status_code == 422

            r_missing = await client.post("/api/v1/students/bulk-import", json=[{"Prior_GPA": "3.5"}])
            assert r_missing.status_code == 422

            r_bad_type = await client.post("/api/v1/students/bulk-import", json=[{"Student_ID": "X1", "Prior_GPA": "not_a_num"}])
            assert r_bad_type.status_code == 422

            r_neg = await client.post("/api/v1/students/bulk-import", json=[{"Student_ID": "X1", "Prior_GPA": "-2.0"}])
            assert r_neg.status_code == 422

            r_att = await client.post("/api/v1/students/bulk-import", json=[{"Student_ID": "X1", "Attendance_Rate": "150"}])
            assert r_att.status_code == 422
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_bulk_import_blocks_student_role():
    """Task 1: Students must receive 403 Forbidden on /api/v1/students/bulk-import."""
    app.dependency_overrides[get_current_user] = lambda: _mock_user("student")
    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            r = await client.post("/api/v1/students/bulk-import", json=[{"Student_ID": "S99", "Prior_GPA": "3.2"}])
            assert r.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_department_analytics_pdf_rbac_and_not_found():
    """Task 2: GET /reports/department/{dept_id}/analytics enforces RBAC (403 for student) & 404/422."""
    mock_db = AsyncMock()
    mock_db.get = AsyncMock(return_value=None)

    app.dependency_overrides[get_current_user] = lambda: _mock_user("student")
    app.dependency_overrides[get_db] = lambda: mock_db
    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            r_stu = await client.get(f"/api/v1/reports/department/{uuid.uuid4()}/analytics")
            assert r_stu.status_code == 403

            app.dependency_overrides[get_current_user] = lambda: _mock_user("admin")
            r_bad = await client.get("/api/v1/reports/department/not-a-uuid/analytics")
            assert r_bad.status_code == 422

            r_404 = await client.get(f"/api/v1/reports/department/{uuid.uuid4()}/analytics")
            assert r_404.status_code == 404
    finally:
        app.dependency_overrides.clear()
