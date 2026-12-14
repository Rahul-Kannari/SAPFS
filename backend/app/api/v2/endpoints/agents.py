"""
v2 Agent API Endpoints
All 8 agents exposed via REST API
"""
# pyrefly: ignore [missing-import]
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
# pyrefly: ignore [missing-import]
from pydantic import BaseModel
from typing import Optional, List, Dict, Any, Literal
from uuid import UUID
import sys, os, logging

from app.db.database import get_db
from app.models.models import Student, StudentPerformanceTimeseries, Prediction, RiskLevel
from app.core.dependencies import get_current_user, require_faculty_or_admin, ensure_student_access

router  = APIRouter(prefix="/agents", tags=["AI Agents v2"])
logger  = logging.getLogger(__name__)

# Lazy-import orchestrator (ml_service may not always be in path)
_orchestrator = None

def get_orchestrator():
    global _orchestrator
    if _orchestrator is None:
        ml_path = _resolve_ml_service_dir()
        if not ml_path:
            logger.warning("ML service directory unavailable; V3 AgentOrchestrator cannot be loaded")
            return None
        try:
            if ml_path not in sys.path:
                sys.path.insert(0, ml_path)
            # pyrefly: ignore [missing-import]
            from agent_orchestrator import AgentOrchestrator
            _orchestrator = AgentOrchestrator()
            if not _orchestrator.ensemble_agent.is_trained:
                logger.warning("AgentOrchestrator loaded without required V3 model artifacts")
            else:
                logger.info(f"AgentOrchestrator loaded from {ml_path}")
        except Exception as e:
            logger.warning(f"Could not load orchestrator from {ml_path}: {e}")
            _orchestrator = None
    return _orchestrator


# ── Pydantic models ────────────────────────────────────────
class PredictionRequestV2(BaseModel):
    student_id:      UUID
    prediction_type: str = "comprehensive"
    use_ensemble:    bool = True
    gpa_scale:       Optional[Literal["4.0", "10.0"]] = None


async def prepare_student_orchestrator_inputs(
    student: Student,
    db: AsyncSession,
    explicit_scale: Optional[str] = None,
):
    """Build canonical AgentOrchestrator inputs from PostgreSQL student, timeseries, and v2 feature tables."""
    from app.models.advanced_models import (
        StudentAcademicFeatures,
        StudentBehavioralFeatures,
        StudentEngagementFeatures,
    )

    ts_rows = (
        await db.execute(
            select(StudentPerformanceTimeseries)
            .where(StudentPerformanceTimeseries.student_id == student.id)
            .order_by(StudentPerformanceTimeseries.semester_number)
        )
    ).scalars().all()

    acad = (
        await db.execute(
            select(StudentAcademicFeatures)
            .where(StudentAcademicFeatures.student_id == student.id)
            .order_by(StudentAcademicFeatures.semester_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    behav = (
        await db.execute(
            select(StudentBehavioralFeatures)
            .where(StudentBehavioralFeatures.student_id == student.id)
            .order_by(StudentBehavioralFeatures.semester_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    eng = (
        await db.execute(
            select(StudentEngagementFeatures)
            .where(StudentEngagementFeatures.student_id == student.id)
            .order_by(StudentEngagementFeatures.semester_number.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    # Determine explicit grading scale without guessing low 10-pt institutional GPAs as 4.0-pt (BUG-018)
    is_base_paper_import = (
        student.final_academic_performance is not None
        and student.cgpa is not None
        and float(student.cgpa) <= 4.0
    )
    if str(explicit_scale) in ("4", "4.0"):
        effective_scale = "4.0"
    elif str(explicit_scale) in ("10", "10.0"):
        effective_scale = "10.0"
    elif is_base_paper_import:
        effective_scale = "4.0"
    else:
        effective_scale = "10.0"

    cgpa_val = float(student.cgpa) if student.cgpa is not None else (2.8 if effective_scale == "4.0" else 7.0)
    att_val = float(student.attendance_pct) if student.attendance_pct is not None else 80.0
    study_val = (
        float(behav.study_hours_per_week)
        if (behav and behav.study_hours_per_week is not None)
        else (float(student.study_hours) if student.study_hours is not None else 15.0)
    )
    assign_raw = float(student.assignment_submission_rate) if student.assignment_submission_rate is not None else 85.0
    assign_val = assign_raw / 100.0 if assign_raw > 1.0 else assign_raw

    # Convert semester-cumulative base-paper LMS_Logins (5..299) to weekly login rate (<=35) expected by v3
    lms_normalized = False
    if behav and behav.lms_login_frequency is not None:
        lms_val: float = float(behav.lms_login_frequency)
    elif student.lms_logins is not None:
        raw_lms = float(student.lms_logins)
        if is_base_paper_import or raw_lms > 35.0:
            lms_val = round(min(35.0, raw_lms / 12.0), 2)
            lms_normalized = True
        else:
            lms_val = raw_lms
    else:
        lms_val = 12.0

    timeseries = [
        {
            "semester": t.semester_number,
            "sgpa": float(t.sgpa) if t.sgpa is not None else cgpa_val,
            "cgpa": float(t.cgpa) if t.cgpa is not None else cgpa_val,
            "attendance_pct": float(t.attendance_percentage) if t.attendance_percentage is not None else att_val,
            "assignment_rate": (
                t.assignments_completed / max(t.assignments_total, 1) if t.assignments_total else assign_val
            ),
            "backlogs": int(t.backlogs) if t.backlogs is not None else 0,
            "credits_earned": t.credits_earned,
            "credits_attempted": t.credits_attempted,
        }
        for t in ts_rows
    ]

    last_sgpa = timeseries[-1]["sgpa"] if timeseries else cgpa_val
    if acad and acad.backlog_count is not None:
        last_backlogs = int(acad.backlog_count)
    elif timeseries:
        last_backlogs = timeseries[-1]["backlogs"]
    else:
        last_backlogs = 0

    raw_features: Dict[str, Any] = {
        "cgpa": cgpa_val,
        "prev_cgpa": cgpa_val,
        "prev_sgpa": last_sgpa,
        "attendance_pct": att_val,
        "assignment_rate": assign_val,
        "backlog_count": last_backlogs,
        "study_hours_per_week": study_val,
        "lms_login_frequency": lms_val,
    }
    if acad:
        for attr in ("avg_assignment_score", "avg_internal_marks", "avg_lab_score", "avg_quiz_score"):
            v = getattr(acad, attr, None)
            if v is not None:
                raw_features[attr] = float(v)
    if behav:
        for attr in ("daily_learning_time_mins", "assignment_submission_delay", "online_course_completion_pct"):
            v = getattr(behav, attr, None)
            if v is not None:
                raw_features[attr] = float(v)
    if eng:
        for attr in (
            "club_participation",
            "hackathon_count",
            "sports_activities",
            "workshop_attendance",
            "technical_event_count",
        ):
            v = getattr(eng, attr, None)
            if v is not None:
                raw_features[attr] = int(v)

    student_meta: Dict[str, Any] = {
        "name": f"{student.first_name} {student.last_name}",
        "cgpa": cgpa_val,
        "current_semester": student.current_semester or 1,
        "risk_level": student.risk_level.value if student.risk_level else "medium",
        "gpa_scale": effective_scale,
    }
    info = {
        "input_gpa_scale": effective_scale,
        "model_gpa_scale": "10.0",
        "is_base_paper_import": is_base_paper_import,
        "lms_normalized_to_weekly": lms_normalized,
        "extended_feature_tables_loaded": bool(acad or behav or eng),
    }
    return raw_features, timeseries, student_meta, info

class AdvisorChatRequest(BaseModel):
    student_id: UUID
    query:      str
    history:    Optional[List[Dict]] = None

class FeatureUpdateRequest(BaseModel):
    student_id:      UUID
    semester_number: int
    academic_year:   str = "2024-25"
    # Academic
    avg_assignment_score:    Optional[float] = None
    avg_internal_marks:      Optional[float] = None
    avg_lab_score:           Optional[float] = None
    avg_quiz_score:          Optional[float] = None
    # Behavioral
    lms_login_frequency:           Optional[int]   = None
    daily_learning_time_mins:      Optional[int]   = None
    assignment_submission_delay:   Optional[float] = None
    online_course_completion_pct:  Optional[float] = None
    study_hours_per_week:          Optional[float] = None
    # Engagement
    club_participation:     Optional[int] = None
    hackathon_count:        Optional[int] = None
    sports_activities:      Optional[int] = None
    workshop_attendance:    Optional[int] = None
    technical_event_count:  Optional[int] = None

class BatchPredictRequest(BaseModel):
    student_ids: Optional[List[UUID]] = None
    department_id: Optional[UUID] = None


# ── Endpoints ──────────────────────────────────────────────
@router.get("/health")
async def agents_health():
    """Health check for v2 agents API."""
    return {"status": "healthy", "version": "v2", "agents_loaded": 8}

@router.post("/predict-v2")
async def predict_v2(
    req: PredictionRequestV2,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin),
):
    """Full 8-agent pipeline prediction for a student."""
    student = await db.get(Student, req.student_id)
    if not student:
        raise HTTPException(404, "Student not found")

    raw_features, timeseries, student_meta, compat_info = await prepare_student_orchestrator_inputs(
        student, db, req.gpa_scale
    )

    from starlette.concurrency import run_in_threadpool
    from app.core.cache import invalidate_dashboard_cache

    orch = get_orchestrator()
    if not orch or not orch.ensemble_agent.is_trained:
        raise HTTPException(
            status_code=503,
            detail="Validated V3 ML Orchestrator artifacts are unavailable",
        )
    try:
        result = await run_in_threadpool(
            orch.run_prediction_pipeline, str(req.student_id), raw_features, timeseries, student_meta
        )
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))

    # Persist genuine v3 prediction and sync Student.risk_level cleanly
    pred_block = result.get("prediction", {})
    risk_block = result.get("risk", {})
    expl_block = result.get("explanation", {})
    risk_map = {"safe": RiskLevel.low, "moderate": RiskLevel.medium, "low": RiskLevel.low, "medium": RiskLevel.medium, "high": RiskLevel.high, "critical": RiskLevel.critical}
    db_risk = risk_map.get(str(risk_block.get("risk_level", "medium")).lower(), RiskLevel.medium)

    prediction_row = Prediction(
        student_id=req.student_id,
        prediction_type=req.prediction_type,
        predicted_gpa=pred_block.get("predicted_gpa"),
        predicted_risk_level=db_risk,
        confidence_score=pred_block.get("confidence_score"),
        feature_importance=expl_block.get("feature_importance"),
        shap_values=expl_block.get("shap_values"),
        recommendations=result.get("recommendations"),
        semester_number=(student.current_semester or 1) + 1,
        model_version=str(pred_block.get("model_version") or ("rule-based-fallback" if pred_block.get("is_rule_based_estimate") else "v3.0-Stacking")),
    )
    db.add(prediction_row)
    student.risk_level = db_risk
    await db.commit()
    await db.refresh(prediction_row)
    await invalidate_dashboard_cache(str(student.user_id) if student.user_id else None)
    result["prediction_id"] = str(prediction_row.id)
    result["db_risk_level"] = db_risk.value
    result["compatibility"] = compat_info
    if compat_info["input_gpa_scale"] == "4.0" and pred_block.get("predicted_gpa") is not None:
        pred_block["predicted_gpa_4pt"] = round(float(pred_block["predicted_gpa"]) / 2.5, 2)

    return result


@router.post("/advisor/chat")
async def advisor_chat(
    req: AdvisorChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
):
    """AI Academic Advisor conversational endpoint grounded in actual PostgreSQL student data."""
    student = await ensure_student_access(req.student_id, current_user, db)
    raw_features, _, student_meta, compat_info = await prepare_student_orchestrator_inputs(student, db)
    latest_pred = (
        await db.execute(
            select(Prediction)
            .where(Prediction.student_id == student.id, Prediction.is_valid == True)
            .order_by(Prediction.prediction_date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    raw_cgpa = float(student.cgpa) if student.cgpa is not None else 0.0
    norm_cgpa = round(raw_cgpa * 2.5, 2) if compat_info["input_gpa_scale"] == "4.0" else round(raw_cgpa, 2)
    context = {
        "name": f"{student.first_name} {student.last_name}",
        "cgpa": norm_cgpa,
        "cgpa_raw": round(raw_cgpa, 2),
        "input_gpa_scale": compat_info["input_gpa_scale"],
        "semester": student.current_semester,
        "risk_level": student.risk_level.value if student.risk_level else "medium",
        "attendance_pct": round(float(raw_features.get("attendance_pct") or 0.0), 1),
        "backlog_count": int(raw_features.get("backlog_count") or 0),
        "predicted_gpa": float(latest_pred.predicted_gpa) if (latest_pred and latest_pred.predicted_gpa is not None) else None,
    }

    orch = get_orchestrator()
    if orch:
        out = orch.chat(req.query, context, req.history)
        out["grounded_profile"] = {
            "cgpa": norm_cgpa,
            "raw_cgpa": context["cgpa_raw"],
            "input_gpa_scale": context["input_gpa_scale"],
            "attendance_pct": context["attendance_pct"],
            "backlog_count": context["backlog_count"],
            "predicted_gpa": context["predicted_gpa"],
            "risk_level": context["risk_level"],
        }
        return out

    return {
        "query": req.query,
        "response": _rule_advice(req.query, context),
        "provider": "rule_based",
        "grounded_profile": context,
        "suggested_questions": [
            "How can I improve my GPA?",
            "What are my weak subjects?",
            "How to clear backlogs?",
        ],
    }


@router.post("/features")
async def upsert_student_features(
    req: FeatureUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin),
):
    """Create or update extended student features in PostgreSQL (academic/behavioral/engagement)."""
    from app.models.advanced_models import StudentAcademicFeatures, StudentBehavioralFeatures, StudentEngagementFeatures

    student = await db.get(Student, req.student_id)
    if not student:
        raise HTTPException(404, "Student not found")

    data = req.model_dump(exclude={"student_id", "semester_number", "academic_year"}, exclude_none=True)
    acad_fields = {"backlog_count", "avg_assignment_score", "avg_internal_marks", "avg_lab_score", "avg_quiz_score"}
    behav_fields = {"lms_login_frequency", "daily_learning_time_mins", "assignment_submission_delay", "online_course_completion_pct", "study_hours_per_week"}
    eng_fields = {"club_participation", "hackathon_count", "sports_activities", "workshop_attendance", "technical_event_count"}

    async def _upsert(model_cls, allowed_keys):
        subset = {k: v for k, v in data.items() if k in allowed_keys}
        if not subset:
            return
        row = (await db.execute(
            select(model_cls).where(model_cls.student_id == req.student_id, model_cls.semester_number == req.semester_number)
        )).scalar_one_or_none()
        if not row:
            row = model_cls(student_id=req.student_id, semester_number=req.semester_number, academic_year=req.academic_year)
            db.add(row)
        for k, v in subset.items():
            setattr(row, k, v)

    await _upsert(StudentAcademicFeatures, acad_fields)
    await _upsert(StudentBehavioralFeatures, behav_fields)
    await _upsert(StudentEngagementFeatures, eng_fields)
    if "study_hours_per_week" in data:
        student.study_hours = data["study_hours_per_week"]
    if "lms_login_frequency" in data:
        student.lms_logins = int(data["lms_login_frequency"])
    await db.commit()

    return {
        "student_id": str(req.student_id),
        "semester_number": req.semester_number,
        "academic_year": req.academic_year,
        "updated_fields": list(data.keys()),
        "persisted": True,
        "status": "ok",
        "message": "Extended features persisted in PostgreSQL.",
    }


@router.get("/features/{student_id}")
async def get_student_features(
    student_id: UUID,
    semester:   Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
):
    """Retrieve extended features for a student from PostgreSQL (no fabricated constants)."""
    from app.models.advanced_models import StudentAcademicFeatures, StudentBehavioralFeatures, StudentEngagementFeatures

    student = await ensure_student_access(student_id, current_user, db)
    sem = semester or student.current_semester

    acad = (await db.execute(
        select(StudentAcademicFeatures)
        .where(StudentAcademicFeatures.student_id == student_id)
        .order_by(StudentAcademicFeatures.semester_number.desc()).limit(1)
    )).scalar_one_or_none()
    behav = (await db.execute(
        select(StudentBehavioralFeatures)
        .where(StudentBehavioralFeatures.student_id == student_id)
        .order_by(StudentBehavioralFeatures.semester_number.desc()).limit(1)
    )).scalar_one_or_none()
    eng = (await db.execute(
        select(StudentEngagementFeatures)
        .where(StudentEngagementFeatures.student_id == student_id)
        .order_by(StudentEngagementFeatures.semester_number.desc()).limit(1)
    )).scalar_one_or_none()

    return {
        "student_id": str(student_id),
        "semester": sem,
        "source": "database",
        "academic": {
            "avg_assignment_score": float(acad.avg_assignment_score) if acad and acad.avg_assignment_score is not None else (float(student.assignment_submission_rate) if student.assignment_submission_rate is not None else None),
            "avg_internal_marks": float(acad.avg_internal_marks) if acad and acad.avg_internal_marks is not None else None,
            "avg_lab_score": float(acad.avg_lab_score) if acad and acad.avg_lab_score is not None else None,
            "avg_quiz_score": float(acad.avg_quiz_score) if acad and acad.avg_quiz_score is not None else None,
            "backlog_count": int(acad.backlog_count) if acad and acad.backlog_count is not None else 0,
        },
        "behavioral": {
            "lms_login_frequency": int(behav.lms_login_frequency) if behav and behav.lms_login_frequency is not None else student.lms_logins,
            "daily_learning_time_mins": int(behav.daily_learning_time_mins) if behav and behav.daily_learning_time_mins is not None else None,
            "assignment_submission_delay": float(behav.assignment_submission_delay) if behav and behav.assignment_submission_delay is not None else None,
            "online_course_completion_pct": float(behav.online_course_completion_pct) if behav and behav.online_course_completion_pct is not None else None,
            "study_hours_per_week": float(behav.study_hours_per_week) if behav and behav.study_hours_per_week is not None else (float(student.study_hours) if student.study_hours is not None else None),
        },
        "engagement": {
            "club_participation": int(eng.club_participation) if eng and eng.club_participation is not None else None,
            "hackathon_count": int(eng.hackathon_count) if eng and eng.hackathon_count is not None else None,
            "sports_activities": int(eng.sports_activities) if eng and eng.sports_activities is not None else None,
            "workshop_attendance": int(eng.workshop_attendance) if eng and eng.workshop_attendance is not None else None,
            "technical_event_count": int(eng.technical_event_count) if eng and eng.technical_event_count is not None else None,
        },
    }


@router.get("/risk-dashboard")
async def get_risk_dashboard(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin),
):
    """Early warning dashboard — risk distribution & top alerts."""
    from sqlalchemy import func
    counts = await db.execute(
        select(Student.risk_level, func.count(Student.id)).group_by(Student.risk_level)
    )
    risk_dist = {str(r[0].value if r[0] else "unknown"): r[1] for r in counts}

    critical = await db.execute(
        select(Student).where(Student.risk_level.in_(["high","critical"])).limit(20)
    )
    alerts = [
        {"student_id": str(s.id),
         "name": f"{s.first_name} {s.last_name}",
         "risk_level": s.risk_level.value if s.risk_level else "high",
         "cgpa": float(s.cgpa or 0),
         "message": f"Student requires immediate attention — CGPA {s.cgpa:.2f}"}
        for s in critical.scalars().all()
    ]
    return {"risk_distribution": risk_dist, "top_alerts": alerts,
            "total_at_risk": sum(risk_dist.get(k, 0) for k in ["high","critical"])}


def _get_diagnostics_validator():
    from pathlib import Path

    search_dirs = []
    ml_dir = _resolve_ml_service_dir()
    if ml_dir:
        search_dirs.append(ml_dir)
    here = Path(__file__).resolve()
    if len(here.parents) > 5:
        search_dirs.append(str(here.parents[5] / "ml_service"))
    search_dirs.append("/app/ml_service")
    for d in search_dirs:
        if os.path.isfile(os.path.join(d, "diagnostics_validator.py")) and d not in sys.path:
            sys.path.insert(0, d)
            break
    # pyrefly: ignore [missing-import]
    import diagnostics_validator  # type: ignore
    return diagnostics_validator


def _resolve_ml_service_dir() -> Optional[str]:
    """Resolve ml_service directory across local repo, /app/ml_service Docker layout, or override env."""
    from pathlib import Path

    env_dir = os.environ.get("SAPFS_ML_SERVICE_DIR")
    candidates: List[Path] = []
    if env_dir:
        candidates.append(Path(env_dir))

    here = Path(__file__).resolve()
    for idx in (5, 4):
        if len(here.parents) > idx:
            candidates.append(here.parents[idx] / "ml_service")
    candidates.extend([
        Path("/app/ml_service"),
        Path("/ml_service"),
        Path.cwd() / "ml_service",
        Path.cwd().parent / "ml_service",
    ])

    seen = set()
    for cand in candidates:
        resolved = os.path.abspath(str(cand))
        if resolved in seen:
            continue
        seen.add(resolved)
        if os.path.isdir(resolved) and (
            os.path.exists(os.path.join(resolved, "agent_orchestrator.py"))
            or os.path.isdir(os.path.join(resolved, "models"))
        ):
            return resolved
    return None


def _unavailable_diagnostics(reason: str) -> Dict[str, Any]:
    return _get_diagnostics_validator().unavailable_diagnostics_response(reason)


def _validate_and_sanitize_diagnostics(payload: Any) -> Optional[Dict[str, Any]]:
    """Validate precomputed diagnostics JSON schema via shared lightweight validator."""
    cleaned = _get_diagnostics_validator().validate_and_sanitize_diagnostics(payload)
    if not cleaned.get("available"):
        return None
    return cleaned


@router.get("/evaluation")
async def get_evaluation_results(
    current_user = Depends(require_faculty_or_admin),
):
    """Retrieve latest verified model evaluation results (leakage-free v3 preferred)."""
    import json
    ml_dir = _resolve_ml_service_dir()
    if not ml_dir:
        raise HTTPException(status_code=503, detail="ML service directory unavailable")
    base_models_dir = os.path.join(ml_dir, "models")
    v3_path = os.path.join(base_models_dir, "evaluation_results_v3.json")
    if os.path.exists(v3_path):
        with open(v3_path, "r") as f:
            data = json.load(f)
        models_dict = dict(data.get("models", {}))
        models_dict["_metadata"] = {
            "protocol": data.get("protocol"),
            "n_features": data.get("n_features"),
            "meta_4_coef": data.get("meta_4_coef"),
            "meta_5_coef": data.get("meta_5_coef"),
            "conformal": data.get("conformal"),
            "calibration": data.get("calibration"),
            "mature_window_metrics": data.get("mature_window_metrics"),
        }
        return models_dict

    raise HTTPException(status_code=503, detail="Verified V3 evaluation results artifact unavailable.")


@router.get("/evaluation/diagnostics")
async def get_evaluation_diagnostics(
    current_user = Depends(require_faculty_or_admin),
):
    """
    Serve privacy-safe ROC curve coordinates and held-out Actual vs. Predicted SGPA pairs
    from validated precomputed JSON or reproducible CSV builder (explicit field allowlist).
    """
    import json
    ml_dir = _resolve_ml_service_dir()
    diag_candidates = []
    if ml_dir:
        diag_candidates.append(os.path.join(ml_dir, "models", "evaluation_diagnostics_v3.json"))

    for diag_json in diag_candidates:
        if os.path.exists(diag_json):
            try:
                with open(diag_json, "r") as f:
                    raw = json.load(f)
                validated = _validate_and_sanitize_diagnostics(raw)
                if validated is not None:
                    return validated
                logger.warning(f"Precomputed diagnostics JSON failed schema validation: {diag_json}")
            except Exception as exc:
                logger.warning(f"Failed loading precomputed diagnostics JSON ({diag_json}): {exc}")

    if ml_dir:
        if ml_dir not in sys.path:
            sys.path.insert(0, ml_dir)
        pred_csv = os.path.abspath(
            os.path.join(ml_dir, "../research_outputs/predictions/test_predictions.csv")
        )
        try:
            # pyrefly: ignore [missing-import]
            from generate_evaluation_diagnostics import build_evaluation_diagnostics_from_csv
            built = build_evaluation_diagnostics_from_csv(pred_csv)
            validated = _validate_and_sanitize_diagnostics(built)
            return validated if validated is not None else _unavailable_diagnostics(
                str(built.get("reason") or "Evaluation diagnostics unavailable.")
            )
        except Exception as exc:
            logger.warning(f"Diagnostics CSV fallback failed cleanly: {exc}")

    return _unavailable_diagnostics("Evaluation diagnostics unavailable.")


@router.get("/research/export")
async def export_research(
    fmt: str = "json",
    current_user = Depends(require_faculty_or_admin),
):
    """Export verified model comparison for research publication."""
    ml_dir = _resolve_ml_service_dir()
    if not ml_dir:
        raise HTTPException(status_code=503, detail="ML service directory unavailable")
    if ml_dir not in sys.path:
        sys.path.insert(0, ml_dir)
    # pyrefly: ignore [missing-import]
    from research.research_exporter import ResearchExporter, load_verified_metrics
    metrics = load_verified_metrics()
    if not metrics:
        raise HTTPException(status_code=503, detail="No verified metrics artifact found. Run ml_service/run_research_suite.py.")
    exp = ResearchExporter(metrics)
    if fmt == "latex":
        return {"latex": exp.get_latex_table()}
    return {
        "models": metrics,
        "format": fmt,
        "message": "Verified leakage-free metrics loaded. Use ?fmt=latex for LaTeX table.",
    }


@router.get("/forecast/{student_id}")
async def get_semester_forecast(
    student_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
):
    """Semester-wise GPA forecast using student longitudinal timeseries."""
    student = await db.get(Student, student_id)
    if not student:
        raise HTTPException(404, "Student not found")

    if getattr(current_user.role, "value", str(current_user.role)) == "student":
        own_stu = (await db.execute(select(Student).where(Student.user_id == current_user.id))).scalar_one_or_none()
        if not own_stu or own_stu.id != student_id:
            raise HTTPException(403, "Not authorized to access another student's forecast")

    ts_result = await db.execute(
        select(StudentPerformanceTimeseries)
        .where(StudentPerformanceTimeseries.student_id == student_id)
        .order_by(StudentPerformanceTimeseries.semester_number)
    )
    ts_rows = ts_result.scalars().all()
    timeseries = [
        {
            "semester": t.semester_number,
            "sgpa": float(t.sgpa) if t.sgpa is not None else (float(student.cgpa) if student.cgpa is not None else 7.0),
            "attendance_pct": float(t.attendance_percentage) if t.attendance_percentage is not None else (
                float(student.attendance_pct) if student.attendance_pct is not None else 75.0
            ),
        }
        for t in ts_rows
    ]
    is_cold_start = False
    if not timeseries:
        is_cold_start = True
        timeseries = [{
            "semester": student.current_semester or 1,
            "sgpa": float(student.cgpa) if student.cgpa is not None else 7.0,
            "attendance_pct": float(student.attendance_pct) if student.attendance_pct is not None else 75.0,
        }]

    ml_dir = _resolve_ml_service_dir()
    if not ml_dir:
        raise HTTPException(status_code=503, detail="ML service directory unavailable")
    if ml_dir not in sys.path:
        sys.path.insert(0, ml_dir)
    # pyrefly: ignore [missing-import]
    from agents.forecasting_agent import ForecastingAgent
    agent = ForecastingAgent()
    out = agent.forecast(timeseries)
    out["is_cold_start"] = is_cold_start
    return out


# ── Helpers ────────────────────────────────────────────────
def _fallback_prediction(student, timeseries):
    cgpa = float(student.cgpa) if student.cgpa is not None else 7.0
    att = float(student.attendance_pct) if student.attendance_pct is not None else 80.0
    back = int(timeseries[-1].get("backlogs", 0)) if timeseries else 0
    est = round(max(0.0, min(10.0, cgpa + (att - 75.0) / 100.0 * 0.4 - back * 0.25)), 2)
    return {
        "prediction": {
            "predicted_gpa": est,
            "semester_result": "Rule-Based Estimate",
            "confidence_score": 0.50,
            "calibrated_risk_prob": None,
            "is_rule_based_estimate": True,
            "prediction_source": "rule_based_fallback",
            "model_version": "rule-based-fallback",
            "is_cold_start": len(timeseries) == 0,
        },
        "risk": {
            "risk_level": str(student.risk_level.value if student.risk_level else "medium"),
            "risk_probability": None,
            "alerts": {},
        },
        "recommendations": {
            "priority_actions": [
                "Advisory only (trained ML artifacts unavailable): maintain attendance above 85% and submit assignments on time"
            ]
        },
        "pipeline_summary": {
            "model_version": "rule-based-fallback",
            "is_rule_based_estimate": True,
            "is_cold_start": len(timeseries) == 0,
        },
    }

def _rule_advice(query: str, ctx: Dict) -> str:
    q = query.lower()
    if "gpa" in q or "improve" in q:
        return "Focus on attendance, timely assignments, and consistent study habits. Aim for 85%+ attendance."
    if "backlog" in q:
        return "Register for supplementary exams immediately. Study 1-2 hours per backlog subject daily."
    if "weak" in q or "subject" in q:
        return "Review your subject-wise scores in the Analytics section. Focus extra time on subjects below 60%."
    return f"As a {ctx.get('risk_level','medium')}-risk student with CGPA {ctx.get('cgpa','N/A')}, focus on consistent study habits and regular attendance."
