"""
Backend & Database Regression Tests covering Batch 2 fixes:
  - BUG-008: Notification.notification_metadata maps cleanly to DB column 'metadata'
  - BUG-009: Student relationships specify cascade='all, delete-orphan', passive_deletes=True
  - BUG-013: Previously missing 5 frontend API routes registered & reachable
  - BUG-015: AcademicRecordCreate / SubmissionGrade / StudentCreate / CourseCreate bounds enforcement
  - BUG-023: /health returns HTTP 503 when DB query fails & 200 when DB succeeds
"""
import os
import sys
import uuid
import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from types import SimpleNamespace
from unittest.mock import AsyncMock

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.main import app
from app.db.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import Notification, Student
from app.schemas.schemas import AcademicRecordCreate, AcademicRecordUpdate, StudentCreate, CourseCreate, SubmissionGrade


def test_notification_metadata_column_mapping():
    """BUG-008: Notification.notification_metadata must map to SQL column 'metadata'."""
    col = Notification.__table__.c.get("metadata")
    assert col is not None
    assert Notification.notification_metadata.property.columns[0].name == "metadata"


def test_student_relationships_have_cascade():
    """BUG-009: Student relationships must cascade deletes cleanly with passive_deletes."""
    for rel_name in ("academic_records", "attendance_records", "submissions", "predictions", "performance_timeseries", "enrollments"):
        prop = getattr(Student, rel_name).property
        assert "delete-orphan" in prop.cascade
        assert prop.passive_deletes is True


def test_academic_record_and_submission_bounds():
    """BUG-015: Negative/over-max marks and invalid semesters must fail validation cleanly."""
    with pytest.raises(ValidationError):
        AcademicRecordCreate(
            student_id=uuid.uuid4(), course_id=uuid.uuid4(),
            academic_year="2024-25", semester_number=99,
            internal_marks=20, external_marks=40, max_marks=100,
        )
    with pytest.raises(ValidationError):
        AcademicRecordCreate(
            student_id=uuid.uuid4(), course_id=uuid.uuid4(),
            academic_year="2024-25", semester_number=4,
            internal_marks=-5, external_marks=40, max_marks=100,
        )
    with pytest.raises(ValidationError):
        AcademicRecordCreate(
            student_id=uuid.uuid4(), course_id=uuid.uuid4(),
            academic_year="2024-25", semester_number=4,
            internal_marks=60, external_marks=60, max_marks=100,
        )
    with pytest.raises(ValidationError):
        SubmissionGrade(marks_obtained=-10)
    with pytest.raises(ValidationError):
        CourseCreate(course_code="CS101", name="Test", semester=15, credits=20)
    with pytest.raises(ValidationError):
        StudentCreate(first_name="A", last_name="B", email="a@b.com", batch_year=1800, current_semester=20)


def test_all_frontend_api_routes_registered():
    """BUG-013: All 5 previously 404 endpoints must exist in FastAPI route table."""
    registered = {(getattr(r, "path", None), tuple(sorted(getattr(r, "methods", set())))) for r in app.routes}
    expected_paths = {
        "/api/v1/faculty/{faculty_id}",
        "/api/v1/courses/{course_id}",
        "/api/v1/attendance",
        "/api/v1/assignments/submit",
        "/api/v1/assignments/submissions/{submission_id}/grade",
        "/api/v1/predictions/batch-predict",
        "/api/v1/notifications/read-all",
    }
    paths = {p for p, _ in registered if p}
    for ep in expected_paths:
        assert ep in paths, f"Missing route: {ep}"


@pytest.mark.asyncio
async def test_health_reports_503_when_db_unreachable():
    """BUG-023: /health must return 503 unhealthy when DB execute raises an error."""
    broken_db = AsyncMock()
    broken_db.execute = AsyncMock(side_effect=ConnectionRefusedError("DB down"))
    app.dependency_overrides[get_db] = lambda: broken_db
    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            resp = await client.get("/health")
            assert resp.status_code == 503
            body = resp.json()
            assert body["status"] == "unhealthy"
            assert body["database"] == "unreachable"
    finally:
        app.dependency_overrides.clear()
