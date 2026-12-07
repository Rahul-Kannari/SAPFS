"""
SAPFS v3 — Leakage-Free Ensemble Training Pipeline
Trains all 5 base models (XGBoost, LightGBM, CatBoost, Random Forest, BiLSTM-Attention)
plus 4-model & 5-model Ridge stacking meta-learners using strict GroupKFold OOF predictions
and fold-only preprocessing on the realistic non-stationary longitudinal benchmark.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import json
import logging
from sklearn.model_selection import GroupShuffleSplit

from data_generator import generate_realistic_longitudinal_dataset
from agents.feature_engineering_agent import CANONICAL_FEATURES
from agents.ensemble_prediction_agent import EnsemblePredictionAgent
from agents.optimization_agent import OptimizationAgent
from agents.risk_warning_agent import RiskWarningAgent
from evaluation.model_evaluator import (
    compute_regression_metrics,
    compute_classification_metrics,
)
from research.research_exporter import ResearchExporter

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)
MODELS_DIR = os.path.join(os.path.dirname(__file__), "models")
os.makedirs(MODELS_DIR, exist_ok=True)


def split_by_student(df, train_frac=0.70, val_frac=0.15, seed=42):
    """Student-level disjoint train/val/test split (zero student overlap)."""
    gss1 = GroupShuffleSplit(n_splits=1, test_size=(1.0 - train_frac), random_state=seed)
    tr_idx, tmp_idx = next(gss1.split(df, groups=df["student_id"]))
    df_tr = df.iloc[tr_idx].reset_index(drop=True)
    df_tmp = df.iloc[tmp_idx].reset_index(drop=True)

    rel_test = (1.0 - train_frac - val_frac) / (1.0 - train_frac)
    gss2 = GroupShuffleSplit(n_splits=1, test_size=rel_test, random_state=seed)
    va_idx, te_idx = next(gss2.split(df_tmp, groups=df_tmp["student_id"]))
    df_va = df_tmp.iloc[va_idx].reset_index(drop=True)
    df_te = df_tmp.iloc[te_idx].reset_index(drop=True)
    return df_tr, df_va, df_te


if __name__ == "__main__":
    print("=" * 70)
    print("  SAPFS v3 — LEAKAGE-FREE HYBRID STACKING TRAINING PIPELINE")
    print("=" * 70)

    df = generate_realistic_longitudinal_dataset(n_students=2000, seed=42)
    df_tr, df_va, df_te = split_by_student(df, 0.70, 0.15, seed=42)
    logger.info(f"[Train] Students disjoint -> Train: {len(df_tr)}, Val: {len(df_va)}, Test: {len(df_te)}")

    opt_agent = OptimizationAgent(n_trials=12, cv_folds=3, seed=42)
    best_params = opt_agent.load()
    if not best_params:
        from agents.feature_engineering_agent import FeatureEngineeringAgent
        fe_tmp = FeatureEngineeringAgent()
        fe_res = fe_tmp.run(df_tr, fit=True)
        X_opt = fe_res["features_df"][fe_res["feature_names"]].values
        y_opt = df_tr["next_sgpa"].values
        best_params = opt_agent.optimize(X_opt, y_opt, groups=df_tr["student_id"].values)

    ens_agent = EnsemblePredictionAgent(include_bilstm=True, seed=42)
    train_summary = ens_agent.fit_end_to_end(
        df_train=df_tr,
        df_val=df_va,
        active_features=CANONICAL_FEATURES,
        best_params=best_params,
        n_splits=5,
        seq_len=4,
        bilstm_epochs=25,
        save_artifacts=True,
    )
    logger.info(f"[Train] Meta-learner 5-model coefs: {train_summary['meta_5_coef']}")

    # Risk classifier trained strictly on df_tr aligned features
    fe_tr = ens_agent.fe_agent.transform(df_tr)
    X_tr_scaled = fe_tr["features_df"][ens_agent.feature_names].values
    risk_agent = RiskWarningAgent()
    y_risk_prob = np.array([
        risk_agent.compute_risk_probability(df_tr.iloc[i].to_dict())
        for i in range(len(df_tr))
    ])
    risk_agent.train(X_tr_scaled, y_risk_prob, feature_names=ens_agent.feature_names)

    # Evaluate on untouched df_te
    preds_te = ens_agent.predict_dataframe(df_te, seq_len=4)
    y_te = df_te["next_sgpa"].values
    eval_models = {}
    for m_name, y_p in preds_te.items():
        reg = compute_regression_metrics(y_te, y_p)
        cls = compute_classification_metrics(y_te, y_p, threshold=6.0)
        eval_models[m_name] = {**reg, **cls, "n_test_samples": len(y_te)}

    conformal_eval = ens_agent.conformal.evaluate(y_te, preds_te["stacking_5"])
    cal_eval = ens_agent.calibrator.evaluate(y_te, preds_te["stacking_5"])

    out_bundle = {
        "protocol": "Protocol B: Student-Level Disjoint Holdout (70/15/15, seed=42)",
        "n_features": len(ens_agent.feature_names),
        "feature_names": ens_agent.feature_names,
        "meta_4_coef": train_summary["meta_4_coef"],
        "meta_5_coef": train_summary["meta_5_coef"],
        "conformal": conformal_eval,
        "calibration": cal_eval,
        "models": eval_models,
    }
    with open(os.path.join(MODELS_DIR, "evaluation_results_v3.json"), "w") as f:
        json.dump(out_bundle, f, indent=2)
    with open(os.path.join(MODELS_DIR, "ensemble_metrics_v2.json"), "w") as f:
        json.dump(
            {k: {"mae": v["mae"], "rmse": v["rmse"], "r2": v["r2"], "accuracy": v["tolerance_acc_050"]}
             for k, v in eval_models.items()},
            f,
            indent=2,
        )

    exporter = ResearchExporter(eval_models)
    exporter.export_all()

    print("\n" + "=" * 70)
    print("  UNTOUCHED STUDENT-LEVEL TEST SUMMARY (Protocol B, seed=42)")
    print("=" * 70)
    for m_name, m in eval_models.items():
        print(
            f"  {m_name:<20} MAE={m['mae']:.4f}  RMSE={m['rmse']:.4f}  "
            f"R2={m['r2']:.4f}  TolAcc(±0.5)={m['tolerance_acc_050']*100:.1f}%  "
            f"AtRisk-F1={m['f1_score']*100:.1f}%  AUC={m['roc_auc']:.4f}"
        )
    print("=" * 70)
