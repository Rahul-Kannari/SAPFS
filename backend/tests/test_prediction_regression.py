"""
Regression tests reproducing verified Section 24 prediction implementation defects:
  1. AgentOrchestrator cold-start crash when timeseries=[] (KeyError: 'sgpa')
  2. AgentOrchestrator 10-pt vs 4-pt scale cliff (cgpa=3.8 -> 9.5; 4.0->4.5 drop)
  3. AgentOrchestrator accepting negative / out-of-range academic inputs
  4. AgentOrchestrator falsy zero handling (0.0 attendance/cgpa overwritten)
  5. AgentOrchestrator untrained fallback KNNImputer 1-row ValueError
  6. ForecastingAgent claiming model_used='BiLSTM-Attention' when running rule_based_forecast
  7. ScenarioSimulationRequest missing Pydantic validation bounds (500% att, -3 gpa, -4 backlogs)
  8. v2 /agents/predict-v2 using cgpa instead of last SGPA, hardcoding backlog_count=0,
     failing to persist Prediction / update Student.risk_level, and falsy zero handling
"""
import math
import os
import sys
import uuid
import pytest
from pydantic import ValidationError

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ML_DIR = os.path.abspath(os.path.join(BACKEND_DIR, "..", "ml_service"))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

from agent_orchestrator import AgentOrchestrator
from agents.forecasting_agent import ForecastingAgent
from app.schemas.schemas import ScenarioSimulationRequest


@pytest.fixture(scope="module")
def trained_orch():
    return AgentOrchestrator(load_trained=True)


def test_cold_start_empty_timeseries_no_keyerror(trained_orch):
    """DEFECT-01: Empty timeseries with scalar cgpa must not raise KeyError: 'sgpa'."""
    res = trained_orch.run_prediction_pipeline(
        student_id="reg-cold-1",
        raw_features={
            "cgpa": 7.8,
            "attendance_pct": 88.0,
            "assignment_rate": 0.90,
            "backlog_count": 0,
            "study_hours_per_week": 20.0,
            "lms_login_frequency": 15,
        },
        timeseries=[],
        student_meta={"name": "Cold Start", "cgpa": 7.8, "current_semester": 1},
    )
    assert 0.0 <= res["prediction"]["predicted_gpa"] <= 10.0
    assert res["risk"]["risk_level"] in ("safe", "moderate", "high", "critical")


def test_ten_point_low_cgpa_not_misclassified_as_four_point(trained_orch):
    """DEFECT-02: Genuine 10-pt low performer (cgpa=3.8) must NOT be scaled x2.5 to 9.5 ('safe')."""
    base = {
        "attendance_pct": 62.0,
        "assignment_rate": 0.55,
        "backlog_count": 3,
        "study_hours_per_week": 7.0,
        "lms_login_frequency": 4,
    }
    res_38 = trained_orch.run_prediction_pipeline(
        student_id="reg-38",
        raw_features={**base, "cgpa": 3.8, "prev_cgpa": 3.8, "prev_sgpa": 3.8},
        timeseries=[{"semester": 1, "sgpa": 3.8, "cgpa": 3.8, "attendance_pct": 62.0, "backlogs": 3}],
        student_meta={"name": "Low 3.8", "cgpa": 3.8, "current_semester": 2},
    )
    res_45 = trained_orch.run_prediction_pipeline(
        student_id="reg-45",
        raw_features={**base, "cgpa": 4.5, "prev_cgpa": 4.5, "prev_sgpa": 4.5},
        timeseries=[{"semester": 1, "sgpa": 4.5, "cgpa": 4.5, "attendance_pct": 62.0, "backlogs": 3}],
        student_meta={"name": "Low 4.5", "cgpa": 4.5, "current_semester": 2},
    )
    assert res_38["prediction"]["input_scale"] == "10.0"
    assert res_38["prediction"]["predicted_gpa"] <= res_45["prediction"]["predicted_gpa"] + 0.5


def test_explicit_four_point_scale_normalized_when_requested(trained_orch):
    """When gpa_scale='4.0' is explicitly passed, 4-pt GPA normalizes once by x2.5 and matches 10-pt predictions."""
    raw_4pt = {"cgpa": 3.85, "prev_cgpa": 3.85, "prev_sgpa": 3.85, "attendance_pct": 95.0, "assignment_rate": 0.95, "backlog_count": 0}
    ts_4pt = [
        {"semester": 1, "sgpa": 3.60, "cgpa": 3.60, "attendance_pct": 92.0},
        {"semester": 2, "sgpa": 3.85, "cgpa": 3.73, "attendance_pct": 95.0},
    ]
    meta_4pt = {"name": "US Scale", "cgpa": 3.85, "current_semester": 2, "gpa_scale": "4.0"}

    raw_10pt = {"cgpa": 9.625, "prev_cgpa": 9.625, "prev_sgpa": 9.625, "attendance_pct": 95.0, "assignment_rate": 0.95, "backlog_count": 0}
    ts_10pt = [
        {"semester": 1, "sgpa": 9.0, "cgpa": 9.0, "attendance_pct": 92.0},
        {"semester": 2, "sgpa": 9.625, "cgpa": 9.325, "attendance_pct": 95.0},
    ]
    meta_10pt = {"name": "Ten Scale", "cgpa": 9.625, "current_semester": 2, "gpa_scale": "10.0"}

    # 1. Exact single-pass 4.0 -> 10.0 mathematical conversion (3.85 * 2.5 = 9.625; no double normalization)
    norm_4pt, scale_4 = trained_orch._validate_and_normalize(raw_4pt, ts_4pt, meta_4pt)
    norm_10pt, scale_10 = trained_orch._validate_and_normalize(raw_10pt, ts_10pt, meta_10pt)
    assert scale_4 == 4.0
    assert scale_10 == 10.0
    assert norm_4pt["cgpa"] == pytest.approx(9.625, abs=1e-4)
    assert norm_4pt["prev_cgpa"] == pytest.approx(9.625, abs=1e-4)
    assert norm_4pt["prev_sgpa"] == pytest.approx(9.625, abs=1e-4)
    assert norm_4pt == norm_10pt
    assert ts_4pt[0]["sgpa"] == 3.60 and ts_4pt[1]["sgpa"] == 3.85

    # 2. Equivalent 4-pt and 10-pt inputs yield equivalent V3 predictions & semester history
    res_4pt = trained_orch.run_prediction_pipeline("reg-4pt", raw_4pt, ts_4pt, meta_4pt)
    res_10pt = trained_orch.run_prediction_pipeline("reg-10pt-eq", raw_10pt, ts_10pt, meta_10pt)

    assert res_4pt["prediction"]["input_scale"] == "4.0 -> 10.0 normalized"
    assert res_10pt["prediction"]["input_scale"] == "10.0"
    for res in (res_4pt, res_10pt):
        assert res["prediction"]["is_rule_based_estimate"] is False
        assert res["prediction"]["prediction_source"] == "trained_ensemble_v3"
        assert res["prediction"]["model_version"] == "v3.0-Stacking"
        assert res["pipeline_summary"]["model_version"] == "v3.0"
        pred_val = res["prediction"]["predicted_gpa"]
        assert math.isfinite(pred_val) and 0.0 <= pred_val <= 10.0

    assert res_4pt["prediction"]["predicted_gpa"] == pytest.approx(res_10pt["prediction"]["predicted_gpa"], abs=0.01)
    assert res_4pt["prediction"]["base_predictions"] == res_10pt["prediction"]["base_predictions"]
    assert [h["sgpa"] for h in res_4pt["forecast"]["historical"]] == [pytest.approx(9.0, abs=1e-4), pytest.approx(9.625, abs=1e-4)]

    # 3. Negative controls: unscaled 3.85 on 10-pt scale predicts lower; out-of-range >4.0 fails validation
    res_unscaled = trained_orch.run_prediction_pipeline(
        "reg-unscaled-neg",
        {"cgpa": 3.85, "prev_cgpa": 3.85, "prev_sgpa": 3.85, "attendance_pct": 95.0, "assignment_rate": 0.95, "backlog_count": 0},
        ts_4pt,
        {"name": "Unscaled Neg", "cgpa": 3.85, "current_semester": 2, "gpa_scale": "10.0"},
    )
    assert res_unscaled["prediction"]["input_scale"] == "10.0"
    assert res_unscaled["forecast"]["historical"][1]["sgpa"] == pytest.approx(3.85, abs=1e-4)
    assert res_4pt["prediction"]["predicted_gpa"] > res_unscaled["prediction"]["predicted_gpa"] + 1.0

    with pytest.raises(ValueError):
        trained_orch._validate_and_normalize({"cgpa": 4.2}, [], {"gpa_scale": "4.0"})
    with pytest.raises(ValueError):
        trained_orch._validate_and_normalize({"cgpa": 9.625}, [], {"gpa_scale": "4.0"})


def test_orchestrator_rejects_negative_and_out_of_range_inputs(trained_orch):
    """DEFECT-03: Negative or out-of-range academic inputs must raise ValueError cleanly."""
    with pytest.raises(ValueError):
        trained_orch.run_prediction_pipeline(
            "reg-neg-1", {"cgpa": -2.0, "attendance_pct": 80.0}, [], {"cgpa": -2.0}
        )
    with pytest.raises(ValueError):
        trained_orch.run_prediction_pipeline(
            "reg-over-1", {"cgpa": 7.5, "attendance_pct": 150.0}, [], {"cgpa": 7.5}
        )
    with pytest.raises(ValueError):
        trained_orch.run_prediction_pipeline(
            "reg-over-2", {"cgpa": 12.5, "attendance_pct": 85.0}, [], {"cgpa": 12.5}
        )
    with pytest.raises(ValueError):
        trained_orch.run_prediction_pipeline(
            "reg-neg-bl", {"cgpa": 7.5, "attendance_pct": 85.0, "backlog_count": -1}, [], {"cgpa": 7.5}
        )


def test_falsy_zero_attendance_and_cgpa_preserved(trained_orch):
    """DEFECT-04: Legitimate 0.0 cgpa/attendance/study_hours must not silently become defaults (7.0/80)."""
    res_zero = trained_orch.run_prediction_pipeline(
        student_id="reg-zero",
        raw_features={"cgpa": 0.0, "attendance_pct": 0.0, "assignment_rate": 0.0, "backlog_count": 0, "study_hours_per_week": 0.0},
        timeseries=[],
        student_meta={"name": "Zero", "cgpa": 0.0, "current_semester": 1},
    )
    assert res_zero["prediction"]["predicted_gpa"] < 5.5
    assert res_zero["risk"]["risk_level"] in ("high", "critical")


def test_untrained_orchestrator_fallback_does_not_crash_knnimputer():
    """DEFECT-05: AgentOrchestrator(load_trained=False) must handle 1-row partial fallback without ValueError."""
    orch_untrained = AgentOrchestrator(load_trained=False)
    res = orch_untrained.run_prediction_pipeline(
        student_id="reg-untrained",
        raw_features={"cgpa": 7.2, "attendance_pct": 82.0},
        timeseries=[],
        student_meta={"name": "Untrained", "cgpa": 7.2, "current_semester": 1},
    )
    assert 0.0 <= res["prediction"]["predicted_gpa"] <= 10.0


def test_forecasting_agent_honest_model_provenance():
    """DEFECT-06: Trajectory rule_based extrapolation must not masquerade as BiLSTM-Attention."""
    fa = ForecastingAgent(arch="bilstm_attention")
    fa.is_trained = True  # Even if TF weights loaded, rule_based_forecast only extrapolates trends
    out = fa.forecast([{"semester": 1, "sgpa": 7.0, "attendance_pct": 80.0}, {"semester": 2, "sgpa": 7.4, "attendance_pct": 82.0}])
    assert "BiLSTM-Attention" not in out["model_used"]


def test_scenario_simulation_schema_bounds():
    """DEFECT-07: ScenarioSimulationRequest must reject out-of-range attendance/GPA/backlogs."""
    with pytest.raises(ValidationError):
        ScenarioSimulationRequest(current_gpa=7.5, target_attendance=500.0, target_assignment_rate=0.9, target_backlogs=0)
    with pytest.raises(ValidationError):
        ScenarioSimulationRequest(current_gpa=-1.0, target_attendance=80.0, target_assignment_rate=0.8, target_backlogs=0)
    with pytest.raises(ValidationError):
        ScenarioSimulationRequest(current_gpa=7.5, target_attendance=80.0, target_assignment_rate=0.8, target_backlogs=-2)
    with pytest.raises(ValidationError):
        ScenarioSimulationRequest(current_gpa=7.5, target_attendance=80.0, target_assignment_rate=1.5, target_backlogs=0)


def test_platt_calibrated_risk_probability_never_zero_or_one(trained_orch):
    """Batch 3 fix: High-performing and low-performing predictions must emit bounded Platt risk probs in [0.001, 0.999]."""
    high_res = trained_orch.run_prediction_pipeline(
        student_id="reg-platt-high",
        raw_features={"cgpa": 9.4, "attendance_pct": 98.0, "assignment_rate": 0.98, "backlog_count": 0, "study_hours_per_week": 28.0, "lms_login_frequency": 25},
        timeseries=[{"semester": 1, "sgpa": 9.2, "cgpa": 9.2, "attendance_pct": 97.0, "backlogs": 0}],
        student_meta={"name": "Topper", "cgpa": 9.4, "current_semester": 2},
    )
    low_res = trained_orch.run_prediction_pipeline(
        student_id="reg-platt-low",
        raw_features={"cgpa": 3.2, "attendance_pct": 40.0, "assignment_rate": 0.25, "backlog_count": 5, "study_hours_per_week": 2.0, "lms_login_frequency": 1},
        timeseries=[{"semester": 1, "sgpa": 3.4, "cgpa": 3.4, "attendance_pct": 45.0, "backlogs": 5}],
        student_meta={"name": "Critical", "cgpa": 3.2, "current_semester": 2},
    )
    assert 0.001 <= high_res["prediction"]["calibrated_risk_prob"] <= 0.999
    assert 0.001 <= low_res["prediction"]["calibrated_risk_prob"] <= 0.999
    assert high_res["prediction"]["is_rule_based_estimate"] is False
    assert high_res["prediction"]["prediction_source"] == "trained_ensemble_v3"


def test_untrained_orchestrator_flags_rule_based_estimate():
    """Batch 3 fix: Untrained/cold-start fallback must explicitly label is_rule_based_estimate=True."""
    orch_untrained = AgentOrchestrator(load_trained=False)
    res = orch_untrained.run_prediction_pipeline(
        student_id="reg-rule-label",
        raw_features={"cgpa": 7.4, "attendance_pct": 85.0},
        timeseries=[],
        student_meta={"name": "Cold", "cgpa": 7.4, "current_semester": 1},
    )
    assert res["prediction"]["is_rule_based_estimate"] is True
    assert res["prediction"]["prediction_source"] == "rule_based_estimate"
    assert res["prediction"]["model_version"] == "rule-based-fallback"
    assert res["prediction"]["is_cold_start"] is True
    assert res["pipeline_summary"]["is_rule_based_estimate"] is True
    assert res["pipeline_summary"]["model_version"] == "rule-based-fallback"


@pytest.mark.asyncio
async def test_what_if_returns_baseline_vs_scenario_delta_and_disclaimer():
    """Batch 3 fix: /predictions/simulate compares scenario forecast against baseline forecast for same target semester."""
    from httpx import AsyncClient
    from app.main import app
    from app.core.dependencies import get_current_user
    from app.db.database import get_db

    fake_user = type("U", (), {"id": uuid.uuid4(), "role": "faculty", "is_active": True})()

    class DummyDB:
        async def get(self, *args, **kwargs):
            return None
        async def execute(self, *args, **kwargs):
            raise RuntimeError("unused")

    app.dependency_overrides[get_current_user] = lambda: fake_user
    app.dependency_overrides[get_db] = lambda: DummyDB()
    try:
        async with AsyncClient(app=app, base_url="http://test") as client:
            resp = await client.post("/api/v1/predictions/simulate", json={
                "current_gpa": 7.0,
                "target_attendance": 92.0,
                "target_assignment_rate": 0.95,
                "target_backlogs": 0,
            })
        assert resp.status_code == 200
        body = resp.json()
        assert body["persisted_to_official_records"] is False
        assert "baseline_predicted_sgpa" in body
        assert "scenario_predicted_sgpa" in body
        assert round(body["scenario_predicted_sgpa"] - body["baseline_predicted_sgpa"], 2) == body["gpa_delta"]
        assert "baseline_interval_90" in body
        assert "simulation_disclaimer" in body
        assert body["model_version"] == "v3.0-Stacking"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_base_paper_4pt_student_and_cumulative_lms_compatibility(trained_orch):
    """Base-paper 2000-row DB records (4.0 Prior_GPA + cumulative LMS_Logins) adapt cleanly without misclassifying 10-pt records."""
    from types import SimpleNamespace
    from app.api.v2.endpoints.agents import prepare_student_orchestrator_inputs

    class _EmptyRes:
        def scalars(self):
            return self
        def all(self):
            return []
        def scalar_one_or_none(self):
            return None

    class _StubDB:
        async def execute(self, *args, **kwargs):
            return _EmptyRes()

    base_paper_stu = SimpleNamespace(
        id=uuid.uuid4(),
        first_name="Base",
        last_name="Topper",
        cgpa=3.98,
        current_semester=2,
        attendance_pct=97.15,
        study_hours=17.7,
        lms_logins=162,
        assignment_submission_rate=60.54,
        final_academic_performance="Medium",
        risk_level=SimpleNamespace(value="medium"),
    )
    inst_low_stu = SimpleNamespace(
        id=uuid.uuid4(),
        first_name="Inst",
        last_name="AtRisk",
        cgpa=3.80,
        current_semester=2,
        attendance_pct=60.0,
        study_hours=6.0,
        lms_logins=5,
        assignment_submission_rate=50.0,
        final_academic_performance=None,
        risk_level=SimpleNamespace(value="critical"),
    )

    raw_4pt, ts_4pt, meta_4pt, info_4pt = await prepare_student_orchestrator_inputs(base_paper_stu, _StubDB())
    assert info_4pt["input_gpa_scale"] == "4.0"
    assert info_4pt["lms_normalized_to_weekly"] is True
    assert raw_4pt["lms_login_frequency"] == 13.5

    norm_4pt, scale_4 = trained_orch._validate_and_normalize(raw_4pt, ts_4pt, meta_4pt)
    raw_equiv10 = dict(raw_4pt, cgpa=9.95, prev_cgpa=9.95, prev_sgpa=9.95)
    meta_equiv10 = dict(meta_4pt, cgpa=9.95, gpa_scale="10.0")
    norm_equiv10, scale_10 = trained_orch._validate_and_normalize(raw_equiv10, ts_4pt, meta_equiv10)
    assert scale_4 == 4.0 and scale_10 == 10.0
    assert norm_4pt["cgpa"] == pytest.approx(9.95, abs=1e-4)
    assert norm_4pt["prev_cgpa"] == pytest.approx(9.95, abs=1e-4)
    assert norm_4pt["prev_sgpa"] == pytest.approx(9.95, abs=1e-4)
    assert norm_4pt == norm_equiv10

    out_4pt = trained_orch.run_prediction_pipeline(str(base_paper_stu.id), raw_4pt, ts_4pt, meta_4pt)
    out_equiv10 = trained_orch.run_prediction_pipeline("base-equiv-10pt", raw_equiv10, ts_4pt, meta_equiv10)
    assert out_4pt["prediction"]["input_scale"] == "4.0 -> 10.0 normalized"
    assert out_4pt["prediction"]["is_rule_based_estimate"] is False
    assert out_4pt["prediction"]["prediction_source"] == "trained_ensemble_v3"
    assert out_4pt["prediction"]["model_version"] == "v3.0-Stacking"
    assert math.isfinite(out_4pt["prediction"]["predicted_gpa"])
    assert 0.0 <= out_4pt["prediction"]["predicted_gpa"] <= 10.0
    assert out_4pt["prediction"]["predicted_gpa"] == pytest.approx(out_equiv10["prediction"]["predicted_gpa"], abs=0.01)
    assert out_4pt["prediction"]["base_predictions"] == out_equiv10["prediction"]["base_predictions"]
    assert out_4pt["risk"]["risk_level"] == "safe"

    raw_10pt, ts_10pt, meta_10pt, info_10pt = await prepare_student_orchestrator_inputs(inst_low_stu, _StubDB())
    assert info_10pt["input_gpa_scale"] == "10.0"
    assert info_10pt["lms_normalized_to_weekly"] is False
    assert raw_10pt["lms_login_frequency"] == 5.0
    norm_low10, _ = trained_orch._validate_and_normalize(raw_10pt, ts_10pt, meta_10pt)
    assert norm_low10["cgpa"] == pytest.approx(3.80, abs=1e-4)

    out_10pt = trained_orch.run_prediction_pipeline(str(inst_low_stu.id), raw_10pt, ts_10pt, meta_10pt)
    assert out_10pt["prediction"]["input_scale"] == "10.0"
    assert out_10pt["prediction"]["is_rule_based_estimate"] is False
    assert out_10pt["prediction"]["predicted_gpa"] < 6.0
    assert out_4pt["prediction"]["predicted_gpa"] > out_10pt["prediction"]["predicted_gpa"] + 1.5


@pytest.mark.asyncio
async def test_extended_db_feature_tables_flow_to_orchestrator():
    """Optional StudentAcademic/Behavioral/Engagement DB rows populate canonical raw_features."""
    from types import SimpleNamespace
    from app.api.v2.endpoints.agents import prepare_student_orchestrator_inputs

    acad = SimpleNamespace(backlog_count=1, avg_assignment_score=74.0, avg_internal_marks=72.0, avg_lab_score=78.0, avg_quiz_score=70.0)
    behav = SimpleNamespace(study_hours_per_week=14.0, lms_login_frequency=16, daily_learning_time_mins=80, assignment_submission_delay=0.8, online_course_completion_pct=65.0)
    eng = SimpleNamespace(club_participation=2, hackathon_count=1, sports_activities=1, workshop_attendance=2, technical_event_count=3)

    responses = [[], acad, behav, eng]

    class _SeqRes:
        def __init__(self, val):
            self._val = val
        def scalars(self):
            return self
        def all(self):
            return self._val
        def scalar_one_or_none(self):
            return self._val

    class _SeqDB:
        async def execute(self, *args, **kwargs):
            return _SeqRes(responses.pop(0))

    stu = SimpleNamespace(
        id=uuid.uuid4(),
        first_name="Ext",
        last_name="User",
        cgpa=7.5,
        current_semester=3,
        attendance_pct=84.0,
        study_hours=10.0,
        lms_logins=10,
        assignment_submission_rate=82.0,
        final_academic_performance=None,
        risk_level=SimpleNamespace(value="low"),
    )
    raw_f, _, _, info = await prepare_student_orchestrator_inputs(stu, _SeqDB())
    assert info["extended_feature_tables_loaded"] is True
    assert raw_f["avg_internal_marks"] == 72.0
    assert raw_f["daily_learning_time_mins"] == 80.0
    assert raw_f["hackathon_count"] == 1
    assert raw_f["lms_login_frequency"] == 16.0
    assert raw_f["backlog_count"] == 1
