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
LOG_DIR = os.path.join(os.path.dirname(__file__), "logs")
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

        # Normalize input scale explicitly: internal v3 models operate on [0, 10] SGPA scale
        scale_in = 10.0
        raw_norm = dict(raw_features)
        cgpa_in = float(raw_norm.get("cgpa") or student_meta.get("cgpa") or 7.0)
        if 0.0 < cgpa_in <= 4.0:
            scale_in = 4.0
            for k in ("cgpa", "prev_cgpa", "prev_sgpa", "sgpa"):
                if k in raw_norm and raw_norm[k] is not None and float(raw_norm[k]) <= 4.0:
                    raw_norm[k] = round(float(raw_norm[k]) * 2.5, 4)

        # Build historical DataFrame from timeseries + current cutoff row so sequence & causal features align
        rows = []
        if timeseries:
            for t_row in sorted(timeseries, key=lambda x: x.get("semester", 1)):
                sg = float(t_row.get("sgpa", 0.0))
                cg = float(t_row.get("cgpa", sg))
                if scale_in == 4.0 and sg <= 4.0:
                    sg = round(sg * 2.5, 4)
                    cg = round(cg * 2.5, 4)
                merged = dict(raw_norm)
                merged.update({
                    "student_id": student_id,
                    "semester": int(t_row.get("semester", 1)),
                    "sgpa": sg,
                    "cgpa": cg,
                    "attendance_pct": float(t_row.get("attendance_pct", raw_norm.get("attendance_pct", 80.0))),
                    "assignment_rate": float(t_row.get("assignment_rate", raw_norm.get("assignment_rate", 0.85))),
                    "backlogs": int(t_row.get("backlogs", raw_norm.get("backlogs", 0))),
                })
                rows.append(merged)
        else:
            rows.append({
                **raw_norm,
                "student_id": student_id,
                "semester": int(student_meta.get("current_semester", 1)),
            })

        df_hist = pd.DataFrame(rows)

        # ─── Agent 1: Feature Engineering (strict transform if fitted!) ───
        t = time.time()
        if self.fe_agent.is_fitted:
            fe_res = self.fe_agent.transform(df_hist, generate_seqs=True, seq_len=4)
        else:
            fe_res = self.fe_agent.run(df_hist, fit=True, generate_seqs=True, seq_len=4)
        features_df = fe_res["features_df"]
        feat_names = fe_res["feature_names"]
        X_flat = features_df[feat_names].values[-1:].astype(float)
        X_seq = fe_res["X_sequences"][-1:] if "X_sequences" in fe_res else None
        raw_last = df_hist.iloc[-1].to_dict()
        self._log("FeatureEngineeringAgent", "completed", int((time.time() - t) * 1000), feat_names[:5])

        # ─── Agent 3: Optimization Params ──────────────────
        t = time.time()
        best_params = self.opt_agent.load()
        self._log("OptimizationAgent", "loaded_params", int((time.time() - t) * 1000), list(best_params.keys()))

        # ─── Agent 2: Ensemble Prediction + Conformal ──────
        t = time.time()
        if self.ensemble_agent.is_trained:
            pred_result = self.ensemble_agent.predict(X_flat, X_seq=X_seq)
        else:
            pred_result = self._rule_based_fallback(raw_last, student_meta)
        pred_result["input_scale"] = f"{int(scale_in)}.0 -> 10.0 normalized" if scale_in == 4.0 else "10.0"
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
            use_model=self.risk_agent.is_trained,
            X_scaled=X_flat[0],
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
            X_row=X_flat[0],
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
            "model_version": "v3.0",
        }
        self._save_log(student_id, result)
        return result

    def chat(self, query: str, student_context: Dict, history: Optional[List] = None) -> Dict:
        return self.advisor_agent.chat(query, student_context, history)

    @staticmethod
    def _rule_based_fallback(features: Dict, meta: Dict) -> Dict:
        cgpa = float(features.get("cgpa") or meta.get("cgpa") or 7.0)
        att = float(features.get("attendance_pct") or 80.0)
        back = float(features.get("backlogs") or 0)
        predicted = round(float(np.clip(cgpa + (att - 75.0) / 100.0 * 0.4 - back * 0.25, 0.0, 10.0)), 2)
        result_class = "Excellent" if predicted >= 8.5 else "Good" if predicted >= 7.0 else "Average" if predicted >= 6.0 else "Below Average"
        return {
            "predicted_gpa": predicted,
            "semester_result": result_class,
            "interval_90": [round(max(0.0, predicted - 0.8), 2), round(min(10.0, predicted + 0.8), 2)],
            "confidence_score": 0.80,
            "base_predictions": {},
        }

    def _save_log(self, student_id: str, result: Dict):
        path = os.path.join(LOG_DIR, f"{student_id}_pipeline.json")
        safe = {k: v for k, v in result.items() if k != "forecast"}
        try:
            with open(path, "w") as f:
                json.dump(safe, f, indent=2, default=str)
        except Exception as e:
            logger.error(f"[Orchestrator] Log save failed: {e}")
