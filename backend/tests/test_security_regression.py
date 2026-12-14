"""
Security regression tests covering Batch 1 fixes:
  - BUG-002: Student horizontal IDOR prevention across student-scoped routes
  - BUG-003: Faculty vertical privilege escalation on POST /api/v1/faculty
  - BUG-010: Mass assignment prevention on AcademicRecordUpdate
  - BUG-011: Sanitized 500 error responses when DEBUG=False
  - BUG-020: Sliding-window login rate limiting (HTTP 429)
  - Refresh tokens rejected as Bearer access tokens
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
from app.core.dependencies import get_current_user, ensure_student_access
from app.core.security import create_access_token, create_refresh_token, check_login_rate_limit, reset_rate_limit_store
from app.schemas.schemas import AcademicRecordUpdate
from fastapi import HTTPException


def test_academic_record_update_blocks_mass_assignment():
    """BUG-010: AcademicRecordUpdate ignores/forbids immutable keys or only accepts grade fields."""
    payload = AcademicRecordUpdate(
        internal_marks=38.0,
        external_marks=52.0,
        max_marks=100.0,
        remarks="Verified",
    )
    dumped = payload.model_dump(exclude_unset=True)
    assert set(dumped.keys()) == {"internal_marks", "external_marks", "max_marks", "remarks"}
    assert "student_id" not in AcademicRecordUpdate.model_fields
    assert "course_id" not in AcademicRecordUpdate.model_fields
    assert "recorded_by" not in AcademicRecordUpdate.model_fields


@pytest.mark.asyncio
async def test_faculty_cannot_create_faculty_admin_required():
    """BUG-003: Faculty caller must receive 403 Forbidden on POST /api/v1/faculty."""
    faculty_user = SimpleNamespace(id=uuid.uuid4(), email="fac@sapfs.edu", role=SimpleNamespace(value="faculty"), is_active=True)
    # Using Role enum comparison (not equal to UserRole.admin)
    app.dependency_overrides[get_current_user] = lambda: faculty_user
    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            resp = await client.post("/api/v1/faculty", json={
                "email": "newfac@sapfs.edu",
                "password": "Password@123",
                "first_name": "New",
                "last_name": "Prof",
            })
            assert resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_ensure_student_access_blocks_other_student():
    """BUG-002: Student A querying Student B UUID must raise HTTP 403."""
    s1_user_id = uuid.uuid4()
    s2_user_id = uuid.uuid4()
    s2_id = uuid.uuid4()

    other_student = SimpleNamespace(id=s2_id, user_id=s2_user_id)
    mock_db = AsyncMock()
    mock_db.get = AsyncMock(return_value=other_student)

    student1_user = SimpleNamespace(id=s1_user_id, role=SimpleNamespace(value="student"), is_active=True)
    with pytest.raises(HTTPException) as exc:
        await ensure_student_access(s2_id, student1_user, mock_db)
    assert exc.value.status_code == 403


def test_login_rate_limiter_enforces_429():
    """BUG-020: Excessive login attempts within window must trigger HTTP 429."""
    from app.core.config import settings
    reset_rate_limit_store()
    try:
        for _ in range(settings.LOGIN_RATE_LIMIT_ATTEMPTS):
            check_login_rate_limit("victim@sapfs.edu", "10.0.0.99")
        with pytest.raises(HTTPException) as exc:
            check_login_rate_limit("victim@sapfs.edu", "10.0.0.99")
        assert exc.value.status_code == 429
    finally:
        reset_rate_limit_store()


@pytest.mark.asyncio
async def test_refresh_token_rejected_as_access_bearer():
    """JWT type confusion: refresh token cannot be used as Bearer access token."""
    tok = create_refresh_token({"sub": str(uuid.uuid4()), "role": "admin"})
    async with AsyncClient(app=app, base_url="http://test") as client:
        resp = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert resp.status_code == 401


@pytest.mark.asyncio
async def test_global_exception_handler_sanitized_in_prod():
    """BUG-011: Global 500 handler must not expose raw exc string when DEBUG=False."""
    from starlette.requests import Request
    from app.main import global_exception_handler
    from app.core.config import settings
    orig = settings.DEBUG
    settings.DEBUG = False
    try:
        scope = {"type": "http", "method": "GET", "path": "/boom", "headers": []}
        res = await global_exception_handler(Request(scope), RuntimeError("postgresql://secret@127.0.0.1:5432"))
        assert res.status_code == 500
        assert b"127.0.0.1" not in res.body
        assert b"postgresql" not in res.body
        assert b'"error"' not in res.body
    finally:
        settings.DEBUG = orig


def test_jwt_validation_rejects_expired_tampered_and_invalid_algorithms():
    """Verify valid, expired, invalid-signature, and invalid-algorithm JWT handling (CVE-2024-33663)."""
    from datetime import timedelta
    from jose import jwt as jose_jwt
    from app.core.config import settings
    from app.core.security import decode_token

    sub = str(uuid.uuid4())
    valid_tok = create_access_token({"sub": sub, "role": "admin"})
    decoded = decode_token(valid_tok)
    assert decoded["sub"] == sub and decoded["type"] == "access"

    expired_tok = create_access_token({"sub": sub, "role": "admin"}, expires_delta=timedelta(seconds=-10))
    with pytest.raises(HTTPException) as exc_exp:
        decode_token(expired_tok)
    assert exc_exp.value.status_code == 401

    wrong_sig_tok = jose_jwt.encode({"sub": sub, "role": "admin", "type": "access"}, "wrong-secret", algorithm="HS256")
    with pytest.raises(HTTPException) as exc_sig:
        decode_token(wrong_sig_tok)
    assert exc_sig.value.status_code == 401

    wrong_alg_tok = jose_jwt.encode({"sub": sub, "role": "admin", "type": "access"}, settings.JWT_SECRET_KEY, algorithm="HS512")
    with pytest.raises(HTTPException) as exc_alg:
        decode_token(wrong_alg_tok)
    assert exc_alg.value.status_code == 401

    import base64, json
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    pld = base64.urlsafe_b64encode(json.dumps({"sub": sub, "role": "admin", "type": "access"}).encode()).rstrip(b"=").decode()
    with pytest.raises(HTTPException) as exc_none:
        decode_token(f"{hdr}.{pld}.")
    assert exc_none.value.status_code == 401


@pytest.mark.asyncio
async def test_multipart_form_data_upload_and_parsing_with_patched_starlette():
    """Verify python-multipart==0.0.34 + FastAPI==0.168.0 + Starlette==1.10.0 handle UploadFile & Form cleanly."""
    from fastapi import FastAPI, File, Form, UploadFile

    probe_app = FastAPI()

    @probe_app.post("/probe-upload")
    async def _probe_upload(note: str = Form(...), file: UploadFile = File(...)):
        data = await file.read()
        return {"note": note, "filename": file.filename, "size": len(data)}

    async with AsyncClient(app=probe_app, base_url="http://test") as client:
        resp = await client.post(
            "/probe-upload",
            data={"note": "ci-check"},
            files={"file": ("students.csv", b"Student_ID,Prior_GPA\nS1,3.5\n", "text/csv")},
        )
    assert resp.status_code == 200
    assert resp.json() == {"note": "ci-check", "filename": "students.csv", "size": 28}
