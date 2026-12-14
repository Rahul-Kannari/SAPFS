# pyrefly: ignore [missing-import]
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from starlette.concurrency import run_in_threadpool
from app.core.cache import invalidate_dashboard_cache
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from typing import List, Dict, Any, Optional
from uuid import UUID
from app.db.database import get_db
from app.models.models import Student, Prediction, StudentPerformanceTimeseries
from app.schemas.schemas import PredictionRequest, PredictionResponse, ScenarioSimulationRequest
from app.core.dependencies import (
    get_current_user,
    require_admin,
    require_faculty_or_admin,
    ensure_student_access,
    get_student_for_user,
    is_student_user,
)
import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/predictions", tags=["Predictions"])

@router.post("/predict")
async def predict_student_performance(
    request: PredictionRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin)
):
    from app.models.models import RiskLevel
    from app.api.v2.endpoints.agents import get_orchestrator, prepare_student_orchestrator_inputs

    student = await db.get(Student, request.student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    orch = get_orchestrator()
    if not orch or not orch.ensemble_agent.is_trained:
        raise HTTPException(status_code=503, detail="Validated v3 ML Orchestrator is unavailable")

    raw_features, ts_data, student_meta, compat_info = await prepare_student_orchestrator_inputs(
        student, db, request.gpa_scale
    )

    try:
        v3_out = await run_in_threadpool(orch.run_prediction_pipeline, str(request.student_id), raw_features, ts_data, student_meta)
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))

    pred_b = v3_out.get("prediction", {})
    risk_b = v3_out.get("risk", {})
    expl_b = v3_out.get("explanation", {})
    risk_map = {"safe": RiskLevel.low, "moderate": RiskLevel.medium, "low": RiskLevel.low, "medium": RiskLevel.medium, "high": RiskLevel.high, "critical": RiskLevel.critical}
    db_risk = risk_map.get(str(risk_b.get("risk_level", "medium")).lower(), RiskLevel.medium)

    prediction = Prediction(
        student_id=request.student_id,
        prediction_type=request.prediction_type,
        predicted_gpa=pred_b.get("predicted_gpa"),
        predicted_risk_level=db_risk,
        confidence_score=pred_b.get("confidence_score"),
        feature_importance=expl_b.get("feature_importance"),
        shap_values=expl_b.get("shap_values"),
        recommendations=v3_out.get("recommendations"),
        semester_number=request.semester_number or (student.current_semester or 1) + 1,
        model_version="v3.0-Stacking",
    )
    db.add(prediction)
    student.risk_level = db_risk
    await db.commit()
    await db.refresh(prediction)
    await invalidate_dashboard_cache(str(student.user_id) if student.user_id else None)

    res_dict = {
        "id": str(prediction.id),
        "student_id": str(prediction.student_id),
        "prediction_type": prediction.prediction_type,
        "predicted_gpa": prediction.predicted_gpa,
        "predicted_gpa_4pt": (
            round(float(prediction.predicted_gpa) / 2.5, 2)
            if compat_info["input_gpa_scale"] == "4.0" and prediction.predicted_gpa is not None
            else None
        ),
        "predicted_risk_level": prediction.predicted_risk_level,
        "confidence_score": prediction.confidence_score,
        "calibrated_risk_prob": pred_b.get("calibrated_risk_prob"),
        "interval_90": pred_b.get("interval_90"),
        "base_models": pred_b.get("base_predictions"),
        "meta_learner": "Ridge Stacking (v3)",
        "architecture": "5-Model Stacking + Conformal Interval (v3.0)",
        "compatibility": compat_info,
        "feature_importance": prediction.feature_importance,
        "shap_values": prediction.shap_values,
        "recommendations": prediction.recommendations,
        "prediction_date": prediction.prediction_date.isoformat() if prediction.prediction_date else None,
        "model_version": "v3.0-Stacking",
    }
    return res_dict

@router.post("/simulate")
async def simulate_academic_scenario(
    request: ScenarioSimulationRequest,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Simulate What-If scenario using the validated v3 Stacking Ensemble with true baseline vs scenario comparison."""
    from app.api.v2.endpoints.agents import get_orchestrator, prepare_student_orchestrator_inputs

    student = None
    ts_data: List[Dict[str, Any]] = []
    baseline_feat: Optional[Dict[str, Any]] = None
    meta: Dict[str, Any] = {}
    compat_info: Dict[str, Any] = {"input_gpa_scale": request.gpa_scale or "10.0", "model_gpa_scale": "10.0"}

    if request.student_id:
        try:
            sid_uuid = UUID(str(request.student_id))
            if is_student_user(current_user):
                student = await ensure_student_access(sid_uuid, current_user, db)
            else:
                student = await db.get(Student, sid_uuid)
            if student:
                baseline_feat, ts_data, meta, compat_info = await prepare_student_orchestrator_inputs(
                    student, db, request.gpa_scale
                )
        except ValueError:
            pass

    orch = get_orchestrator()
    if not orch or not orch.ensemble_agent.is_trained:
        raise HTTPException(status_code=503, detail="Validated v3 ML Orchestrator is unavailable for What-If simulation")

    if baseline_feat is None:
        eff_scale = "4.0" if str(request.gpa_scale) in ("4", "4.0") else "10.0"
        compat_info = {"input_gpa_scale": eff_scale, "model_gpa_scale": "10.0"}
        baseline_feat = {
            "cgpa": float(request.current_gpa),
            "prev_cgpa": float(request.current_gpa),
            "prev_sgpa": float(request.current_gpa),
            "sgpa": float(request.current_gpa),
            "attendance_pct": 80.0,
            "assignment_rate": 0.85,
            "backlog_count": 0,
            "study_hours_per_week": float(request.study_hours_per_week),
            "lms_login_frequency": int(request.lms_login_frequency),
        }
        meta = {
            "name": "Simulation",
            "cgpa": float(request.current_gpa),
            "current_semester": 5,
            "gpa_scale": eff_scale,
        }

    eff_scale = compat_info["input_gpa_scale"]
    base_cgpa_raw = float(baseline_feat["cgpa"])
    base_cgpa_10pt = round(base_cgpa_raw * 2.5, 2) if eff_scale == "4.0" else round(base_cgpa_raw, 2)
    target_sem = ((student.current_semester or 1) + 1) if student else 6

    scenario_feat = dict(baseline_feat)
    scenario_feat["attendance_pct"] = request.target_attendance
    scenario_feat["assignment_rate"] = request.target_assignment_rate
    scenario_feat["backlog_count"] = request.target_backlogs
    if request.study_hours_per_week != 18.0 or student is None:
        scenario_feat["study_hours_per_week"] = float(request.study_hours_per_week)
    if request.lms_login_frequency != 15 or student is None:
        scenario_feat["lms_login_frequency"] = float(request.lms_login_frequency)

    scenario_ts = list(ts_data)
    if scenario_ts:
        last_ts = dict(scenario_ts[-1])
        last_ts["attendance_pct"] = request.target_attendance
        last_ts["assignment_rate"] = (
            request.target_assignment_rate / 100.0
            if request.target_assignment_rate > 1.0
            else request.target_assignment_rate
        )
        last_ts["backlogs"] = request.target_backlogs
        scenario_ts[-1] = last_ts

    try:
        base_out = await run_in_threadpool(orch.run_prediction_pipeline, str(request.student_id or "sim-base"), baseline_feat, ts_data, meta)
        sim_out = await run_in_threadpool(orch.run_prediction_pipeline, str(request.student_id or "sim-scen"), scenario_feat, scenario_ts, meta)
    except ValueError as ve:
        raise HTTPException(status_code=422, detail=str(ve))

    base_pred = base_out.get("prediction", {})
    pred_b = sim_out.get("prediction", {})
    risk_b = sim_out.get("risk", {})
    expl_b = sim_out.get("explanation", {})
    rec_b = sim_out.get("recommendations", {})

    baseline_gpa = float(base_pred.get("predicted_gpa", base_cgpa_10pt))
    sim_gpa = float(pred_b.get("predicted_gpa", base_cgpa_10pt))
    risk_map = {"safe": "low", "moderate": "medium", "high": "high", "critical": "critical"}
    return {
        "current_gpa": base_cgpa_10pt,
        "current_cgpa": base_cgpa_10pt,
        "current_cgpa_raw": round(base_cgpa_raw, 2),
        "input_gpa_scale": eff_scale,
        "baseline_predicted_sgpa": round(baseline_gpa, 2),
        "simulated_gpa": round(sim_gpa, 2),
        "simulated_gpa_4pt": round(sim_gpa / 2.5, 2) if eff_scale == "4.0" else None,
        "scenario_predicted_sgpa": round(sim_gpa, 2),
        "gpa_delta": round(sim_gpa - baseline_gpa, 2),
        "delta_vs_current_cgpa": round(sim_gpa - base_cgpa_10pt, 2),
        "target_semester": target_sem,
        "gpa_scale": "10.0",
        "baseline_interval_90": base_pred.get("interval_90"),
        "simulated_risk_level": risk_map.get(risk_b.get("risk_level", "moderate"), "medium"),
        "risk_probability": risk_b.get("risk_probability"),
        "interval_90": pred_b.get("interval_90"),
        "confidence_score": pred_b.get("confidence_score"),
        "base_models": pred_b.get("base_predictions"),
        "shap_values": expl_b.get("shap_values"),
        "recommendations": {
            "priority": rec_b.get("priority_actions", []),
            "study_tips": [str(x) for x in rec_b.get("study_plan", {}).get("daily_routine", [])],
            "attendance": [f"Target attendance set to {request.target_attendance}%"],
            "assignments": [f"Target assignment completion set to {round(request.target_assignment_rate * 100)}%"],
        },
        "persisted_to_official_records": False,
        "simulation_disclaimer": (
            "Advisory What-If association based on historical training correlations, not a causal guarantee. "
            "Scenarios are not written to official student academic records."
        ),
        "model_version": "v3.0-Stacking",
    }

@router.post("/retrain", status_code=410)
async def trigger_model_retraining(
    current_user = Depends(require_admin),
):
    """Legacy V1 application-triggered retraining endpoint (deprecated and disabled).

    Online predictions use the validated V3 AgentOrchestrator; V3 model training is
    performed exclusively through controlled offline research workflows.
    """
    logger.warning(
        "Blocked deprecated POST /api/v1/predictions/retrain call by admin user %s",
        getattr(current_user, "id", "unknown"),
    )
    raise HTTPException(
        status_code=410,
        detail=(
            "Legacy V1 retraining via POST /api/v1/predictions/retrain is deprecated and disabled. "
            "Operational predictions use the validated V3 stacking ensemble, which is trained exclusively "
            "through a controlled offline research workflow."
        ),
    )

@router.get("/history", response_model=List[PredictionResponse])
async def get_prediction_history(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    query = select(Prediction).where(Prediction.is_valid == True)
    if is_student_user(current_user):
        own_stu = await get_student_for_user(current_user, db)
        if not own_stu:
            return []
        query = query.where(Prediction.student_id == own_stu.id)
    result = await db.execute(query.order_by(desc(Prediction.prediction_date)).limit(limit))
    return result.scalars().all()

@router.get("/student/{student_id}", response_model=List[PredictionResponse])
async def get_student_predictions(
    student_id: UUID,
    limit: int = 10,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    await ensure_student_access(student_id, current_user, db)
    result = await db.execute(
        select(Prediction)
        .where(Prediction.student_id == student_id, Prediction.is_valid == True)
        .order_by(desc(Prediction.prediction_date))
        .limit(limit)
    )
    return result.scalars().all()

@router.get("/risk-report")
async def get_risk_report(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin)
):
    from sqlalchemy import func
    risk_counts = await db.execute(
        select(Student.risk_level, func.count(Student.id))
        .group_by(Student.risk_level)
    )
    counts = {row[0]: row[1] for row in risk_counts}
    
    high_risk = await db.execute(
        select(Student).where(Student.risk_level.in_(["high", "critical"]))
        .order_by(Student.cgpa)
        .limit(20)
    )
    
    return {
        "risk_distribution": counts,
        "high_risk_students": [
            {"id": str(s.id), "name": f"{s.first_name} {s.last_name}", 
             "cgpa": float(s.cgpa or 0), "risk": s.risk_level}
            for s in high_risk.scalars().all()
        ]
    }


@router.api_route("/batch-predict", methods=["GET", "POST"])
async def batch_predict_students(
    department_id: Optional[UUID] = None,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin),
):
    """Run genuine v3 Multi-Agent batch predictions for cohort students and persist to DB."""
    from app.models.models import RiskLevel
    from app.api.v2.endpoints.agents import get_orchestrator, prepare_student_orchestrator_inputs

    query = select(Student)
    if department_id:
        query = query.where(Student.department_id == department_id)
    query = query.limit(max(1, min(limit, 500)))
    students_list = (await db.execute(query)).scalars().all()
    if not students_list:
        return {"processed": 0, "results": [], "model_version": "v3.0-Stacking"}

    orch = get_orchestrator()
    if not orch or not orch.ensemble_agent.is_trained:
        raise HTTPException(status_code=503, detail="v3 ML Orchestrator unavailable")

    risk_map = {"safe": RiskLevel.low, "moderate": RiskLevel.medium, "low": RiskLevel.low, "medium": RiskLevel.medium, "high": RiskLevel.high, "critical": RiskLevel.critical}
    results = []
    for stu in students_list:
        raw_f, ts_list, meta_f, compat_f = await prepare_student_orchestrator_inputs(stu, db)
        try:
            out = await run_in_threadpool(
                orch.run_prediction_pipeline,
                str(stu.id),
                raw_f,
                ts_list,
                meta_f,
            )
            pred_b = out.get("prediction", {})
            risk_b = out.get("risk", {})
            db_risk = risk_map.get(str(risk_b.get("risk_level", "medium")).lower(), RiskLevel.medium)
            p_row = Prediction(
                student_id=stu.id,
                prediction_type="batch_comprehensive",
                predicted_gpa=pred_b.get("predicted_gpa"),
                predicted_risk_level=db_risk,
                confidence_score=pred_b.get("confidence_score"),
                feature_importance=out.get("explanation", {}).get("feature_importance"),
                shap_values=out.get("explanation", {}).get("shap_values"),
                recommendations=out.get("recommendations"),
                semester_number=(stu.current_semester or 1) + 1,
                model_version="v3.0-Stacking",
            )
            db.add(p_row)
            stu.risk_level = db_risk
            results.append({
                "student_id": str(stu.id),
                "name": f"{stu.first_name} {stu.last_name}",
                "predicted_gpa": pred_b.get("predicted_gpa"),
                "risk_level": db_risk.value,
                "risk_probability": risk_b.get("risk_probability"),
            })
        except ValueError as ve:
            results.append({"student_id": str(stu.id), "error": str(ve)})

    await db.commit()
    await invalidate_dashboard_cache()
    return {"processed": len(results), "results": results, "model_version": "v3.0-Stacking"}
