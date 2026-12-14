"""
SAPFS Agent Orchestrator (v3 — Leakage-Free Live Inference)
Coordinates all 8 agents in sequence:
  FE (transform with persisted scaler/imputer) -> Opt -> Ensemble (5-model + conformal)
  -> Forecast -> Risk (calibrated) -> Explain (TreeSHAP + Ridge decomposition)
  -> Recommend -> Advisor
"""
import time
import logging
import json
import os
import numpy as np
import pandas as pd
from typing import Dict, List, Any, Optional

from agents.feature_engineering_agent import FeatureEngineeringAgent
from agents.ensemble_prediction_agent import EnsemblePredictionAgent
from agents.optimization_agent import OptimizationAgent
from agents.risk_warning_agent import RiskWarningAgent
from agents.explainability_agent import ExplainabilityAgent
from agents.recommendation_agent import RecommendationAgent
from agents.forecasting_agent import ForecastingAgent
from agents.advisor_agent import AcademicAdvisorAgent

logger = logging.getLogger(__name__)
LOG_DIR = os.environ.get("SAPFS_ML_LOG_DIR") or os.path.join(os.path.dirname(__file__), "logs")
try:
    os.makedirs(LOG_DIR, exist_ok=True)
except OSError:
    LOG_DIR = "/tmp/sapfs_ml_logs"
    os.makedirs(LOG_DIR, exist_ok=True)


class AgentOrchestrator:
    """Runs the full 8-agent pipeline for a student prediction request."""

    def __init__(self, llm_api_key: Optional[str] = None, load_trained: bool = True):
        self.fe_agent = FeatureEngineeringAgent()
        self.opt_agent = OptimizationAgent(n_trials=15)
        self.ensemble_agent = EnsemblePredictionAgent()
        self.risk_agent = RiskWarningAgent()
        self.explain_agent = ExplainabilityAgent()
        self.rec_agent = RecommendationAgent()
        self.forecast_agent = ForecastingAgent()
        self.advisor_agent = AcademicAdvisorAgent(
            use_llm=llm_api_key is not None, api_key=llm_api_key
        )
        self.execution_log: List[Dict] = []

        if load_trained:
            self.ensemble_agent.load()
            if self.ensemble_agent.fe_agent and self.ensemble_agent.fe_agent.is_fitted:
                self.fe_agent = self.ensemble_agent.fe_agent
            self.risk_agent.load()
            if self.ensemble_agent.bilstm_agent:
                self.forecast_agent = self.ensemble_agent.bilstm_agent

    def _log(self, agent: str, status: str, duration_ms: int, output_keys: List[str]):
        entry = {
            "agent": agent,
            "status": status,
            "duration_ms": duration_ms,
            "output_keys": output_keys,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }
        self.execution_log.append(entry)
        logger.info(f"[Orchestrator] {agent}: {status} ({duration_ms}ms)")

    @staticmethod
    def _opt_float(mapping: Dict[str, Any], *keys: str, default: Optional[float] = None) -> Optional[float]:
        for k in keys:
            if k in mapping and mapping[k] is not None:
                return float(mapping[k])
        return default

    def _validate_and_normalize(
        self,
        raw_features: Dict[str, Any],
        timeseries: List[Dict],
        student_meta: Dict[str, Any],
    ):
        raw_norm = dict(raw_features)
        explicit_scale = student_meta.get("gpa_scale") or raw_norm.get("gpa_scale")
        use_four_pt = str(explicit_scale) in ("4", "4.0")
        scale_in = 4.0 if use_four_pt else 10.0
        max_gpa = 4.0 if use_four_pt else 10.0

        for gk in ("cgpa", "prev_cgpa", "prev_sgpa", "sgpa"):
            if gk in raw_norm and raw_norm[gk] is not None:
                val = float(raw_norm[gk])
                if val < 0.0 or val > max_gpa:
                    raise ValueError(f"Invalid {gk}={val}: must be within [0, {max_gpa}] for {scale_in}-point scale.")
                if use_four_pt:
                    raw_norm[gk] = round(val * 2.5, 4)

        att_in = self._opt_float(raw_norm, "attendance_pct", "attendance")
        if att_in is not None:
            if att_in < 0.0 or att_in > 100.0:
                raise ValueError(f"Invalid attendance_pct={att_in}: must be within [0, 100].")
            raw_norm["attendance_pct"] = att_in

        assign_in = self._opt_float(raw_norm, "assignment_rate", "assignment_submission_rate")
        if assign_in is not None:
            if assign_in < 0.0 or assign_in > 100.0:
                raise ValueError(f"Invalid assignment_rate={assign_in}: must be within [0, 1] or [0, 100].")
            raw_norm["assignment_rate"] = assign_in / 100.0 if assign_in > 1.0 else assign_in

        back_in = self._opt_float(raw_norm, "backlog_count", "backlogs")
        if back_in is not None:
            if back_in < 0:
                raise ValueError(f"Invalid backlogs={back_in}: must be >= 0.")
            raw_norm["backlogs"] = int(back_in)
            raw_norm["backlog_count"] = int(back_in)

        study_in = self._opt_float(raw_norm, "study_hours_per_week", "study_hours")
        if study_in is not None:
            if study_in < 0.0:
                raise ValueError(f"Invalid study_hours_per_week={study_in}: must be >= 0.")
            raw_norm["study_hours_per_week"] = study_in

        lms_in = self._opt_float(raw_norm, "lms_login_frequency", "lms_logins")
        if lms_in is not None:
            if lms_in < 0.0:
                raise ValueError(f"Invalid lms_login_frequency={lms_in}: must be >= 0.")
            raw_norm["lms_login_frequency"] = lms_in

        for t_row in (timeseries or []):
            for gk in ("sgpa", "cgpa"):
                if gk in t_row and t_row[gk] is not None:
                    v = float(t_row[gk])
                    if v < 0.0 or v > max_gpa:
                        raise ValueError(f"Invalid timeseries {gk}={v}: must be within [0, {max_gpa}].")
            t_att = t_row.get("attendance_pct")
            if t_att is not None and (float(t_att) < 0.0 or float(t_att) > 100.0):
                raise ValueError(f"Invalid timeseries attendance_pct={t_att}: must be within [0, 100].")
            t_bl = t_row.get("backlogs")
            if t_bl is not None and float(t_bl) < 0:
                raise ValueError(f"Invalid timeseries backlogs={t_bl}: must be >= 0.")

        return raw_norm, scale_in

    def run_prediction_pipeline(
        self,
        student_id: str,
        raw_features: Dict[str, float],
        timeseries: List[Dict],
        student_meta: Dict,
    ) -> Dict[str, Any]:
        pipeline_start = time.time()
        self.execution_log = []
        result: Dict[str, Any] = {"student_id": student_id}

        raw_norm, scale_in = self._validate_and_normalize(raw_features, timeseries, student_meta)

        default_cgpa = self._opt_float(raw_norm, "cgpa", "sgpa")
        if default_cgpa is None:
            meta_cgpa = self._opt_float(student_meta, "cgpa")
            if meta_cgpa is not None:
                default_cgpa = round(meta_cgpa * 2.5, 4) if scale_in == 4.0 else meta_cgpa
            else:
                default_cgpa = 7.0

        default_att = self._opt_float(raw_norm, "attendance_pct", default=80.0)
        default_assign = self._opt_float(raw_norm, "assignment_rate", default=0.85)
        default_backlogs = int(self._opt_float(raw_norm, "backlogs", "backlog_count", default=0) or 0)
        default_study = self._opt_float(raw_norm, "study_hours_per_week", "study_hours", default=15.0)
        default_lms = self._opt_float(raw_norm, "lms_login_frequency", "lms_logins", default=12.0)
        raw_norm["attendance_pct"] = default_att
        raw_norm["assignment_rate"] = default_assign
        raw_norm["backlogs"] = default_backlogs
        raw_norm["backlog_count"] = default_backlogs
        raw_norm["study_hours_per_week"] = default_study
        raw_norm["lms_login_frequency"] = default_lms

        # Build historical DataFrame from timeseries + current cutoff row preserving exact prev_sgpa order
        rows = []
        if timeseries:
            sorted_ts = sorted(timeseries, key=lambda x: x.get("semester", 1))
            prev_sg_val: Optional[float] = None
            prev_cg_val: Optional[float] = None
            for t_row in sorted_ts:
                sg = float(t_row["sgpa"]) if t_row.get("sgpa") is not None else default_cgpa
                cg = float(t_row["cgpa"]) if t_row.get("cgpa") is not None else sg
                if scale_in == 4.0:
                    sg = round(sg * 2.5, 4)
                    cg = round(cg * 2.5, 4)
                merged = dict(raw_norm)
                t_att = float(t_row["attendance_pct"]) if t_row.get("attendance_pct") is not None else default_att
                t_asg = float(t_row["assignment_rate"]) if t_row.get("assignment_rate") is not None else default_assign
                if t_asg > 1.0:
                    t_asg = t_asg / 100.0
                t_bl = int(t_row["backlogs"]) if t_row.get("backlogs") is not None else default_backlogs
                merged.update({
                    "student_id": student_id,
                    "semester": int(t_row.get("semester", len(rows) + 1)),
                    "sgpa": sg,
                    "cgpa": cg,
                    "prev_sgpa": prev_sg_val,
                    "prev_cgpa": prev_cg_val,
                    "attendance_pct": t_att,
                    "assignment_rate": t_asg,
                    "backlogs": t_bl,
                })
                rows.append(merged)
                prev_sg_val = sg
                prev_cg_val = cg
        else:
            sg_cold = self._opt_float(raw_norm, "sgpa", "prev_sgpa", default=default_cgpa)
            rows.append({
                **raw_norm,
                "student_id": student_id,
                "semester": int(student_meta.get("current_semester") or 1),
                "sgpa": sg_cold,
                "cgpa": default_cgpa,
                "attendance_pct": default_att,
                "assignment_rate": default_assign,
                "backlogs": default_backlogs,
            })

        df_hist = pd.DataFrame(rows)
        raw_last = df_hist.iloc[-1].to_dict()

        # ─── Agent 1: Feature Engineering (strict transform if fitted!) ───
        t = time.time()
        if self.fe_agent.is_fitted:
            fe_res = self.fe_agent.transform(df_hist, generate_seqs=True, seq_len=4)
            features_df = fe_res["features_df"]
            feat_names = fe_res["feature_names"]
            X_flat = features_df[feat_names].values[-1:].astype(float)
            X_seq = fe_res["X_sequences"][-1:] if "X_sequences" in fe_res else None
            self._log("FeatureEngineeringAgent", "completed", int((time.time() - t) * 1000), feat_names[:5])
        else:
            df_ext = self.fe_agent.extract_features(df_hist)
            feat_names = list(self.fe_agent.active_features)
            X_flat = None
            X_seq = None
            self._log("FeatureEngineeringAgent", "fallback_unfitted", int((time.time() - t) * 1000), feat_names[:5])

        # ─── Agent 3: Optimization Params ──────────────────
        t = time.time()
        best_params = self.opt_agent.load()
        self._log("OptimizationAgent", "loaded_params", int((time.time() - t) * 1000), list(best_params.keys()))

        # ─── Agent 2: Ensemble Prediction + Conformal ──────
        t = time.time()
        is_fallback = not (self.ensemble_agent.is_trained and X_flat is not None)
        if not is_fallback:
            pred_result = self.ensemble_agent.predict(X_flat, X_seq=X_seq)
            pred_result["is_rule_based_estimate"] = False
            pred_result["prediction_source"] = "trained_ensemble_v3"
            pred_result["model_version"] = "v3.0-Stacking"
        else:
            pred_result = self._rule_based_fallback(raw_last, student_meta)
        pred_result["is_cold_start"] = len(timeseries) == 0
        pred_result["input_scale"] = "4.0 -> 10.0 normalized" if scale_in == 4.0 else "10.0"
        result["prediction"] = pred_result
        self._log("EnsemblePredictionAgent", "completed", int((time.time() - t) * 1000), ["predicted_gpa", "interval_90", "calibrated_risk_prob"])

        # ─── Agent 7: Semester Forecast ───────────────────
        t = time.time()
        ts_scaled = [{"semester": r["semester"], "sgpa": r["sgpa"], "attendance_pct": r["attendance_pct"]} for r in rows]
        forecast_result = self.forecast_agent.forecast(ts_scaled)
        result["forecast"] = forecast_result
        self._log("ForecastingAgent", "completed", int((time.time() - t) * 1000), ["full_trajectory", "forecast"])

        # ─── Agent 4: Risk Detection ──────────────────────
        t = time.time()
        cal_prob = pred_result.get("calibrated_risk_prob")
        risk_result = self.risk_agent.predict_risk(
            raw_last,
            student_name=student_meta.get("name", "Student"),
            use_model=bool(self.risk_agent.is_trained and X_flat is not None),
            X_scaled=X_flat[0] if X_flat is not None else None,
            calibrated_prob=cal_prob,
        )
        result["risk"] = risk_result
        self._log("RiskWarningAgent", "completed", int((time.time() - t) * 1000), ["risk_level", "risk_probability", "alerts"])

        # ─── Agent 5: Explainability (TreeSHAP + Ridge) ────
        t = time.time()
        ridge_weights = {}
        if self.ensemble_agent.is_trained and hasattr(self.ensemble_agent.meta_learner, "coef_"):
            m_names = list(self.ensemble_agent.base_models.keys())
            coefs = self.ensemble_agent.meta_learner.coef_
            ridge_weights = {m_names[i]: float(coefs[i]) for i in range(min(len(m_names), len(coefs)))}

        explain_result = self.explain_agent.explain_prediction(
            features=raw_last,
            predicted_gpa=pred_result.get("predicted_gpa", 7.0),
            risk_level=risk_result.get("risk_level", "moderate"),
            feature_names=feat_names,
            X_row=X_flat[0] if X_flat is not None else None,
            base_models=self.ensemble_agent.base_models if self.ensemble_agent.is_trained else None,
            ridge_weights=ridge_weights,
        )
        result["explanation"] = explain_result
        self._log("ExplainabilityAgent", "completed", int((time.time() - t) * 1000), ["shap_values", "positive_factors", "negative_factors"])

        # ─── Agent 6: Recommendations ─────────────────────
        t = time.time()
        rec_result = self.rec_agent.generate(
            features=raw_last,
            predicted_gpa=pred_result.get("predicted_gpa", 7.0),
            risk_level=risk_result.get("risk_level", "moderate"),
            shap_explanation=explain_result,
            student_history=ts_scaled,
        )
        result["recommendations"] = rec_result
        self._log("RecommendationAgent", "completed", int((time.time() - t) * 1000), ["priority_actions", "study_plan"])

        result["pipeline_summary"] = {
            "student_id": student_id,
            "total_duration_ms": int((time.time() - pipeline_start) * 1000),
            "agents_run": len(self.execution_log),
            "execution_log": self.execution_log,
            "model_version": "rule-based-fallback" if is_fallback else "v3.0",
            "is_rule_based_estimate": is_fallback,
            "is_cold_start": len(timeseries) == 0,
        }
        self._save_log(student_id, result)
        return result

    def chat(self, query: str, student_context: Dict, history: Optional[List] = None) -> Dict:
        return self.advisor_agent.chat(query, student_context, history)

    @staticmethod
    def _rule_based_fallback(features: Dict, meta: Dict) -> Dict:
        cgpa = float(features["cgpa"]) if features.get("cgpa") is not None else (
            float(meta["cgpa"]) if meta.get("cgpa") is not None else 7.0
        )
        att = float(features["attendance_pct"]) if features.get("attendance_pct") is not None else 80.0
        back = float(features["backlogs"]) if features.get("backlogs") is not None else 0.0
        predicted = round(float(np.clip(cgpa + (att - 75.0) / 100.0 * 0.4 - back * 0.25, 0.0, 10.0)), 2)
        result_class = "Excellent" if predicted >= 8.5 else "Good" if predicted >= 7.0 else "Average" if predicted >= 6.0 else "Below Average"
        return {
            "predicted_gpa": predicted,
            "semester_result": result_class,
            "interval_90": [round(max(0.0, predicted - 0.8), 2), round(min(10.0, predicted + 0.8), 2)],
            "confidence_score": 0.50,
            "calibrated_risk_prob": None,
            "base_predictions": {},
            "is_rule_based_estimate": True,
            "prediction_source": "rule_based_estimate",
            "model_version": "rule-based-fallback",
        }

    def _save_log(self, student_id: str, result: Dict):
        path = os.path.join(LOG_DIR, f"{student_id}_pipeline.json")
        safe = {k: v for k, v in result.items() if k != "forecast"}
        try:
            with open(path, "w") as f:
                json.dump(safe, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"[Orchestrator] Log save failed: {e}")
