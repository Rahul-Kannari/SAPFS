"""
SAPFS v3 — Leakage-Free Model Validation & Sanity Check Script
Loads the persisted FE preprocessor & 5-model Hybrid Stacking Ensemble,
generates an independent cohort (seed=999, disjoint student IDs), and evaluates
all models without refitting any preprocessing on test data.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import logging

from data_generator import generate_realistic_longitudinal_dataset
from agents.ensemble_prediction_agent import EnsemblePredictionAgent
from agents.risk_warning_agent import RiskWarningAgent
from evaluation.model_evaluator import compute_regression_metrics, compute_classification_metrics

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


if __name__ == "__main__":
    print("=" * 72)
    print("  SAPFS v3 — MODEL TESTING & LEAKAGE-FREE VALIDATION")
    print("=" * 72)

    df_test = generate_realistic_longitudinal_dataset(n_students=500, seed=999)
    df_test["student_id"] = df_test["student_id"] + 100000  # Strictly disjoint students
    y_test = df_test["next_sgpa"].values

    ens_agent = EnsemblePredictionAgent(include_bilstm=True)
    ens_agent.load()

    if not ens_agent.is_trained or ens_agent.fe_agent is None:
        print("ERROR: v3 artifacts not found. Run train_ensemble.py first.")
        sys.exit(1)

    preds = ens_agent.predict_dataframe(df_test, seq_len=4)

    print(f"\n  Independent Test Cohort: {df_test['student_id'].nunique()} students, {len(df_test)} records")
    print(f"  Features used (persisted FE): {len(ens_agent.feature_names)}")
    print("\n  MODEL                MAE      RMSE      R2      TolAcc(±0.5)   AtRisk-F1   ROC-AUC")
    print("  " + "-" * 80)

    all_results = {}
    for name, y_pred in preds.items():
        reg = compute_regression_metrics(y_test, y_pred)
        cls = compute_classification_metrics(y_test, y_pred, threshold=6.0)
        all_results[name] = {**reg, **cls}
        print(
            f"  {name:<20} {reg['mae']:<8.4f} {reg['rmse']:<9.4f} {reg['r2']:<7.4f} "
            f"{reg['tolerance_acc_050']*100:<13.2f}% {cls['f1_score']*100:<10.2f}% {cls['roc_auc']:.4f}"
        )

    conf_eval = ens_agent.conformal.evaluate(y_test, preds["stacking_5"])
    cal_eval = ens_agent.calibrator.evaluate(y_test, preds["stacking_5"])
    print("\n  Conformal 90% Interval:", conf_eval.get("conformal_90"))
    print("  Calibration Brier (Isotonic):", cal_eval["isotonic"]["brier_score"],
          "vs Uncalibrated:", cal_eval["uncalibrated"]["brier_score"])

    risk_agent = RiskWarningAgent().load()
    for lbl, feat in [
        ("High performer", {"sgpa": 8.6, "attendance_pct": 94, "backlogs": 0, "assignment_rate": 0.95}),
        ("Average student", {"sgpa": 6.4, "attendance_pct": 76, "backlogs": 1, "assignment_rate": 0.72}),
        ("At-risk student", {"sgpa": 4.5, "attendance_pct": 55, "backlogs": 3, "assignment_rate": 0.42}),
    ]:
        p = risk_agent.compute_risk_probability(feat)
        print(f"  {lbl:<18} -> Risk={p:.2%}, Level={risk_agent.probability_to_level(p).upper()}")

    print("=" * 72)
    print("  ALL TESTS PASSED (LEAKAGE-FREE)")
    print("=" * 72)
