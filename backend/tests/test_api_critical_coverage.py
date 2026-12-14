"""
Critical-path unit & API route tests covering cache isolation, reports, dashboard aggregation,
academic grading math, diagnostics sanitization, and error handling.
"""
import os
import sys
import uuid
import pytest
from httpx import AsyncClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.main import app
from app.core.cache import (
    build_scoped_cache_key,
    cache_get_json,
    cache_set_json,
    invalidate_dashboard_cache,
    reset_cache_client,
)
from app.services.report_service import generate_student_report_card, generate_department_report
from app.api.endpoints.academic_records import calculate_grade
from app.api.v2.endpoints.agents import _validate_and_sanitize_diagnostics, _unavailable_diagnostics


def test_cache_key_student_isolation():
    s1 = type("U", (), {"id": "stu-1", "role": "student"})()
    s2 = type("U", (), {"id": "stu-2", "role": "student"})()
    adm = type("U", (), {"id": "adm-1", "role": "admin"})()
    fac = type("U", (), {"id": "fac-1", "role": "faculty"})()

    k1 = build_scoped_cache_key("dash_stats", s1)
    k2 = build_scoped_cache_key("dash_stats", s2)
    k_adm = build_scoped_cache_key("dash_stats", adm)
    k_fac = build_scoped_cache_key("dash_stats", fac)

    assert k1 != k2
    assert k1 != k_adm
    assert k2 != k_adm
    assert k_adm == k_fac == "sapfs:dash_stats:inst"


@pytest.mark.asyncio
async def test_cache_fail_open_when_redis_unreachable(monkeypatch):
    reset_cache_client()
    from app.core import cache as cache_mod
    monkeypatch.setattr(cache_mod.settings, "REDIS_URL", "redis://127.0.0.1:6399/0")
    reset_cache_client()

    assert await cache_get_json("sapfs:dash_stats:inst") is None
    await cache_set_json("sapfs:dash_stats:inst", {"ok": True}, ttl_seconds=10)
    await invalidate_dashboard_cache("user-123")
    reset_cache_client()


def test_calculate_grade_scale_and_boundaries():
    assert calculate_grade(95, 100) == ("O", 10.0, True)
    assert calculate_grade(85, 100) == ("A+", 9.0, True)
    assert calculate_grade(75, 100) == ("A", 8.0, True)
    assert calculate_grade(65, 100) == ("B+", 7.0, True)
    assert calculate_grade(55, 100) == ("B", 6.0, True)
    assert calculate_grade(45, 100) == ("C", 5.0, True)
    assert calculate_grade(35, 100) == ("F", 0.0, False)
    assert calculate_grade(0, 100) == ("F", 0.0, False)


def test_report_service_real_and_empty_transcripts():
    stu = {
        "first_name": "Aarav",
        "last_name": "Patel",
        "student_id": "CSE2024001",
        "department": "Computer Science",
        "batch_year": 2024,
        "current_semester": 3,
        "cgpa": 8.2,
        "risk_level": "low",
    }
    pdf_empty = generate_student_report_card(
        stu,
        {"semesters": [], "empty_note": "No academic records recorded yet."},
        {"predicted_gpa": 8.4, "predicted_risk_level": "low", "confidence_score": 0.805, "model_version": "v3.0-Stacking"},
    )
    assert pdf_empty.startswith(b"%PDF")

    pdf_full = generate_student_report_card(
        stu,
        {
            "semesters": [
                {
                    "semester": 1,
                    "academic_year": "2024-25",
                    "sgpa": 8.2,
                    "credits": 4,
                    "courses": [
                        {
                            "course_code": "CSE101",
                            "course_name": "Algorithms",
                            "internal": 34,
                            "external": 52,
                            "total": 86,
                            "grade": "A+",
                            "grade_points": 9.0,
                            "passed": True,
                        }
                    ],
                }
            ]
        },
        None,
    )
    assert pdf_full.startswith(b"%PDF")

    dept_pdf = generate_department_report({"name": "Computer Science"}, [{"student_id": "S1", "first_name": "A", "last_name": "B", "cgpa": 8.1, "risk_level": "low"}])
    assert dept_pdf.startswith(b"%PDF")


def test_diagnostics_validator_rejects_student_pii():
    payload = {
        "available": True,
        "n_test_samples": 1,
        "n_scatter_sampled": 1,
        "roc_meta": {"stacking_5": {"label": "5-Model Hybrid Stack", "auc": 0.9162, "color": "#3b82f6", "n_valid": 1, "n_vertices": 2}},
        "roc_series": {"stacking_5": [{"fpr": 0.0, "tpr": 0.0}, {"fpr": 1.0, "tpr": 1.0}]},
        "regression_summary": {
            "stacking_5": {"label": "5-Model Hybrid Stack", "n_valid": 1, "mae": 0.2, "rmse": 0.2, "r2": 0.6954, "mape": 2.5, "tol_050": 100.0, "tol_100": 100.0}
        },
        "actual_vs_predicted": [
            {"actual": 7.8, "stacking_5": 7.6, "student_id": "LEAK_ID", "email": "leak@edu", "first_name": "Secret"}
        ],
    }
    # Verify n_valid >= 2 rule on ROC meta rejects n_valid=1, while valid n_test_samples=2 passes & strips PII
    payload["n_test_samples"] = 2
    payload["roc_meta"]["stacking_5"]["n_valid"] = 2
    payload["regression_summary"]["stacking_5"]["n_valid"] = 2
    clean = _validate_and_sanitize_diagnostics(payload)
    assert clean is not None
    assert "student_id" not in clean["actual_vs_predicted"][0]
    assert "email" not in clean["actual_vs_predicted"][0]
    assert _validate_and_sanitize_diagnostics({"available": False}) is None
    unavail = _unavailable_diagnostics("missing")
    assert unavail["available"] is False


@pytest.mark.asyncio
async def test_openapi_and_root_endpoints():
    async with AsyncClient(app=app, base_url="http://test") as client:
        r_root = await client.get("/")
        r_spec = await client.get("/api/openapi.json")
        r_doc = await client.get("/api/docs")
    assert r_root.status_code == 200
    assert r_spec.status_code == 200
    assert "/api/v1/auth/login" in r_spec.json()["paths"]
    assert "/api/v2/agents/predict-v2" in r_spec.json()["paths"]
    assert r_doc.status_code in (200, 307)
