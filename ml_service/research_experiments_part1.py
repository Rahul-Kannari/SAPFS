"""
SAPFS Research Experiments — Part 1
Covers:
  - Dataset Provenance & Statistics (Kaggle, Original Generator, Sample CSV, Realistic Benchmark, UCI)
  - All 14 Models under Protocol B (5 seeds: 42, 123, 2026, 2027, 3407)
  - Protocols A, C, D, E
  - Multi-Horizon Forecasting (Recursive vs Direct, h = 1, 2, 3)
  - Conformal Prediction Intervals & Risk Probability Calibration
  - External Real-World Validation on UCI Student Performance (Math & Portuguese)
"""
import os
import json
import time
import logging
import numpy as np
import pandas as pd
from typing import Dict, List, Any, Tuple
from scipy import stats

from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.tree import DecisionTreeRegressor
from sklearn.model_selection import (
    train_test_split,
    GroupShuffleSplit,
    GroupKFold,
    KFold,
    StratifiedKFold,
)

from data_generator import (
    generate_legacy_dataset,
    generate_realistic_longitudinal_dataset,
)
from agents.feature_engineering_agent import (
    FeatureEngineeringAgent,
    FEATURE_GROUPS,
    ENGINEERED_FEATURES,
    CANONICAL_FEATURES,
)
from agents.forecasting_agent import ForecastingAgent
from agents.ensemble_prediction_agent import EnsemblePredictionAgent
from agents.optimization_agent import OptimizationAgent
from evaluation.model_evaluator import (
    compute_regression_metrics,
    compute_classification_metrics,
)

logger = logging.getLogger(__name__)


def split_student_disjoint(df: pd.DataFrame, seed: int = 42, train_frac: float = 0.70, val_frac: float = 0.15):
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


def run_dataset_provenance(project_root: str, tables_dir: str) -> Dict[str, Any]:
    """Audit all datasets and produce DATA_DICTIONARY.csv & DATASET_STATISTICS.csv."""
    kaggle_path = os.path.join(project_root, "student_performance_dataset.csv")
    sample_path = os.path.join(project_root, "ml_training/data/sample_dataset.csv")
    uci_mat_path = os.path.join(project_root, "research_outputs/external_data/uci_student_performance/student-mat.csv")
    uci_por_path = os.path.join(project_root, "research_outputs/external_data/uci_student_performance/student-por.csv")

    df_kaggle = pd.read_csv(kaggle_path)
    df_sample = pd.read_csv(sample_path)
    df_legacy = generate_legacy_dataset(n_students=2000, seed=42)
    df_real_bench = generate_realistic_longitudinal_dataset(n_students=2000, seed=42)

    # Check Kaggle predictive signal empirically
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import cross_val_score
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline

    Xk = df_kaggle.drop(columns=["Student_ID", "Final_Academic_Performance"]).copy()
    Xk["Gender"] = (Xk["Gender"] == "Male").astype(int)
    yk = df_kaggle["Final_Academic_Performance"].map({"Low": 0, "Medium": 1, "High": 2}).values
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    k_maj = float(np.bincount(yk).max() / len(yk))
    k_lr = float(cross_val_score(make_pipeline(StandardScaler(), LogisticRegression(max_iter=500)), Xk, yk, cv=cv).mean())
    k_rf = float(cross_val_score(RandomForestClassifier(n_estimators=100, random_state=42), Xk, yk, cv=cv).mean())
    k_corrs = {
        c: round(float(np.corrcoef(Xk[c].values, yk)[0, 1]), 4)
        for c in Xk.columns
    }

    # Dataset Statistics CSV
    stats_rows = [
        {
            "Dataset": "Kaggle Student Learning Performance",
            "Path": "student_performance_dataset.csv",
            "Origin": "Public Kaggle (freshersstaff, CC0)",
            "Rows": len(df_kaggle),
            "Students": df_kaggle["Student_ID"].nunique(),
            "Columns": df_kaggle.shape[1],
            "Missing_Values": int(df_kaggle.isnull().sum().sum()),
            "Duplicates": int(df_kaggle.drop(columns=["Student_ID"]).duplicated().sum()),
            "Target_Variable": "Final_Academic_Performance (Low/Med/High)",
            "Scale": "4.0 Prior_GPA; 3-class target",
            "Notes": f"Empirically verified null signal: max |r|={max(abs(v) for v in k_corrs.values()):.4f}; RF CV={k_rf:.4f} < Maj={k_maj:.4f}",
        },
        {
            "Dataset": "Legacy Sample Longitudinal CSV",
            "Path": "ml_training/data/sample_dataset.csv",
            "Origin": "Synthetic (pre-existing demo CSV)",
            "Rows": len(df_sample),
            "Students": df_sample["student_id"].nunique(),
            "Columns": df_sample.shape[1],
            "Missing_Values": int(df_sample.isnull().sum().sum()),
            "Duplicates": int(df_sample.duplicated().sum()),
            "Target_Variable": "sgpa",
            "Scale": "10.0 SGPA/CGPA",
            "Notes": f"511 rows assign_completed>total; 299 rows credits_earned>attempted; excluded from benchmark",
        },
        {
            "Dataset": "Legacy Synthetic Generator (train_ensemble.py)",
            "Path": "ml_service/data_generator.py::generate_legacy_dataset",
            "Origin": "Synthetic (2000x8 -> 14000 transitions, seed=42)",
            "Rows": len(df_legacy),
            "Students": df_legacy["student_id"].nunique(),
            "Columns": df_legacy.shape[1],
            "Missing_Values": int(df_legacy.isnull().sum().sum()),
            "Duplicates": 0,
            "Target_Variable": "next_sgpa",
            "Scale": "10.0 SGPA",
            "Notes": "Over-deterministic (sigma=0.12, fixed latent traits, prev_cgpa==cgpa)",
        },
        {
            "Dataset": "SAPFS-Longitudinal-v3 Benchmark",
            "Path": "ml_service/data_generator.py::generate_realistic_longitudinal_dataset",
            "Origin": "Synthetic Non-Stationary AR(1) + Shocks (2000x8 -> 14000 transitions, seed=42)",
            "Rows": len(df_real_bench),
            "Students": df_real_bench["student_id"].nunique(),
            "Columns": df_real_bench.shape[1],
            "Missing_Values": int(df_real_bench.isnull().sum().sum()),
            "Duplicates": 0,
            "Target_Variable": "next_sgpa (at-risk < 6.0)",
            "Scale": "10.0 SGPA",
            "Notes": f"Mean next_sgpa={df_real_bench['next_sgpa'].mean():.2f}±{df_real_bench['next_sgpa'].std():.2f}; At-risk rate={(df_real_bench['next_sgpa']<6.0).mean()*100:.1f}%",
        },
    ]

    for label, uci_p in [("UCI Student Performance (Math)", uci_mat_path), ("UCI Student Performance (Portuguese)", uci_por_path)]:
        if os.path.exists(uci_p):
            udf = pd.read_csv(uci_p, sep=";")
            stats_rows.append({
                "Dataset": label,
                "Path": os.path.relpath(uci_p, project_root),
                "Origin": "Real-World Public (Cortez & Silva 2008, UCI #320, CC BY 4.0)",
                "Rows": len(udf),
                "Students": len(udf),
                "Columns": udf.shape[1],
                "Missing_Values": int(udf.isnull().sum().sum()),
                "Duplicates": int(udf.duplicated().sum()),
                "Target_Variable": "G3 (0-20; At-risk G3 < 10)",
                "Scale": "0-20 Portuguese grading scale",
                "Notes": f"Pass rate={(udf['G3']>=10).mean()*100:.1f}%; Mean G3={udf['G3'].mean():.2f}±{udf['G3'].std():.2f}",
            })

    pd.DataFrame(stats_rows).to_csv(os.path.join(tables_dir, "DATASET_STATISTICS.csv"), index=False)

    # Data Dictionary CSV for Canonical 31-feature benchmark
    dict_rows = []
    fe = FeatureEngineeringAgent()
    df_ext = fe.extract_features(df_real_bench.head(20))
    group_lookup = {}
    for g, cols in FEATURE_GROUPS.items():
        for c in cols:
            group_lookup[c] = g
    for c in ENGINEERED_FEATURES:
        group_lookup[c] = "engineered"

    formulas = {
        "prev_sgpa": "SGPA_{i, t-1} (NaN at t=1)",
        "prev_cgpa": "mean_{k=1..t-1}(SGPA_{i,k}) (NaN at t=1)",
        "sgpa": "SGPA_{i, t}",
        "cgpa": "mean_{k=1..t}(SGPA_{i,k})",
        "attendance_pct": "Attended_Classes / Total_Classes * 100 at t",
        "assignment_rate": "assignments_completed / max(assignments_total, 1) at t",
        "credit_completion_rate": "credits_earned / max(credits_attempted, 1) at t",
        "backlogs": "Failed courses count in semester t",
        "engagement_score": "0.2*club + 0.3*hackathon + 0.1*sports + 0.2*workshop + 0.2*tech_events",
        "learning_intensity": "0.6*study_hours_per_week + 0.4*(daily_learning_time_mins/60)",
        "academic_health": "clip((cgpa*10 - backlogs*5)/100, 0, 1)",
        "digital_engagement": "0.5*lms_login_frequency + 0.5*(online_course_completion_pct/100)",
        "submission_discipline": "1 / (1 + max(0, assignment_submission_delay))",
        "performance_delta": "sgpa_t - prev_sgpa_t (0 at t=1)",
        "sgpa_roll3_mean": "mean(SGPA_{i, max(1,t-2)..t})",
        "sgpa_volatility": "std(SGPA_{i, 1..t}) (0 at t=1)",
        "attendance_trend": "attendance_pct_t - attendance_pct_{t-1} (0 at t=1)",
    }

    for c in CANONICAL_FEATURES:
        s = df_real_bench[c] if c in df_real_bench.columns else df_ext[c]
        dict_rows.append({
            "Feature": c,
            "Group": group_lookup.get(c, "other"),
            "Dtype": str(s.dtype),
            "Observed_Min": round(float(s.min(skipna=True)), 4),
            "Observed_Max": round(float(s.max(skipna=True)), 4),
            "Observed_Mean": round(float(s.mean(skipna=True)), 4),
            "Missing_Count_Raw": int(df_real_bench[c].isnull().sum()) if c in df_real_bench.columns else 0,
            "Available_At_Cutoff_t": True,
            "Formula_Or_Definition": formulas.get(c, f"Observed semester t {group_lookup.get(c, '')} indicator"),
            "Imputation_Strategy": "Zero-fill discrete/delta at t=1; fold-fit KNNImputer(k=5) for continuous",
            "Leakage_Risk": "None (strictly <= t)",
        })
    pd.DataFrame(dict_rows).to_csv(os.path.join(tables_dir, "DATA_DICTIONARY.csv"), index=False)

    return {
        "kaggle_audit": {
            "n_rows": len(df_kaggle),
            "class_distribution": df_kaggle["Final_Academic_Performance"].value_counts().to_dict(),
            "majority_cv_acc": round(k_maj, 4),
            "logreg_cv_acc": round(k_lr, 4),
            "rf_cv_acc": round(k_rf, 4),
            "correlations_with_target": k_corrs,
        },
        "benchmark_summary": {
            "n_students": int(df_real_bench["student_id"].nunique()),
            "n_transitions": int(len(df_real_bench)),
            "n_canonical_features": len(CANONICAL_FEATURES),
            "next_sgpa_mean": round(float(df_real_bench["next_sgpa"].mean()), 4),
            "next_sgpa_std": round(float(df_real_bench["next_sgpa"].std()), 4),
            "at_risk_prevalence": round(float((df_real_bench["next_sgpa"] < 6.0).mean()), 4),
        },
        "stats_rows": stats_rows,
    }


def evaluate_14_models_on_split(
    df_tr: pd.DataFrame,
    df_va: pd.DataFrame,
    df_te: pd.DataFrame,
    best_params: Dict[str, Any],
    seed: int = 42,
    bilstm_epochs: int = 20,
    n_oof_splits: int = 5,
    save_main_artifacts: bool = False,
) -> Dict[str, Any]:
    """
    Train & evaluate all 14 required models on identical student-level train/val/test splits:
      1. mean_baseline
      2. persistence_baseline
      3. linear_regression
      4. ridge_regression
      5. decision_tree
      6. random_forest
      7. xgboost
      8. lightgbm
      9. catboost
     10. lstm
     11. bilstm
     12. bilstm_attention
     13. stacking_4
     14. stacking_5
    """
    y_tr = df_tr["next_sgpa"].values
    y_va = df_va["next_sgpa"].values
    y_te = df_te["next_sgpa"].values

    fe = FeatureEngineeringAgent()
    tr_res = fe.run(df_tr, fit=True, generate_seqs=True, seq_len=4)
    va_res = fe.transform(df_va, generate_seqs=True, seq_len=4)
    te_res = fe.transform(df_te, generate_seqs=True, seq_len=4)

    fcols = tr_res["feature_names"]
    X_tr = tr_res["features_df"][fcols].values
    X_va = va_res["features_df"][fcols].values
    X_te = te_res["features_df"][fcols].values

    X_tr_seq = tr_res["X_sequences"]
    X_va_seq = va_res["X_sequences"]
    X_te_seq = te_res["X_sequences"]

    preds: Dict[str, np.ndarray] = {}

    # 1. Mean baseline
    dummy = DummyRegressor(strategy="mean").fit(X_tr, y_tr)
    preds["mean_baseline"] = np.clip(dummy.predict(X_te), 0.0, 10.0)

    # 2. Persistence baseline (previous semester SGPA = current cutoff sgpa_t)
    preds["persistence_baseline"] = np.clip(df_te["sgpa"].values.astype(float), 0.0, 10.0)

    # 3. Linear Regression
    lr = LinearRegression().fit(X_tr, y_tr)
    preds["linear_regression"] = np.clip(lr.predict(X_te), 0.0, 10.0)

    # 4. Ridge Regression
    ridge_alpha = best_params.get("ridge", {}).get("alpha", 10.0)
    ridge_reg = Ridge(alpha=ridge_alpha).fit(X_tr, y_tr)
    preds["ridge_regression"] = np.clip(ridge_reg.predict(X_te), 0.0, 10.0)

    # 5. Decision Tree
    dt = DecisionTreeRegressor(max_depth=6, min_samples_leaf=15, random_state=seed).fit(X_tr, y_tr)
    preds["decision_tree"] = np.clip(dt.predict(X_te), 0.0, 10.0)

    # 10. Unidirectional LSTM
    bp_bilstm = best_params.get("bilstm", {})
    lstm_agent = ForecastingAgent(arch="lstm")
    lstm_hist = lstm_agent.train(
        X_tr_seq, y_tr, X_val_seq=X_va_seq, y_val=y_va,
        epochs=bilstm_epochs,
        batch_size=bp_bilstm.get("batch_size", 128),
        hidden_units=bp_bilstm.get("hidden_units", 64),
        dropout_rate=bp_bilstm.get("dropout_rate", 0.25),
        learning_rate=bp_bilstm.get("learning_rate", 1e-3),
        save_model_flag=False, seed=seed,
    )
    preds["lstm"] = lstm_agent.predict_sequences(X_te_seq)

    # 11. BiLSTM (without attention)
    bilstm_plain = ForecastingAgent(arch="bilstm")
    bilstm_plain_hist = bilstm_plain.train(
        X_tr_seq, y_tr, X_val_seq=X_va_seq, y_val=y_va,
        epochs=bilstm_epochs,
        batch_size=bp_bilstm.get("batch_size", 128),
        hidden_units=bp_bilstm.get("hidden_units", 64),
        dropout_rate=bp_bilstm.get("dropout_rate", 0.25),
        learning_rate=bp_bilstm.get("learning_rate", 1e-3),
        save_model_flag=False, seed=seed,
    )
    preds["bilstm"] = bilstm_plain.predict_sequences(X_te_seq)

    # 6-9, 12, 13, 14: End-to-end GroupKFold OOF Hybrid Stacking Agent
    ens = EnsemblePredictionAgent(include_bilstm=True, seed=seed)
    ens_summary = ens.fit_end_to_end(
        df_train=df_tr,
        df_val=df_va,
        active_features=CANONICAL_FEATURES,
        best_params=best_params,
        n_splits=n_oof_splits,
        seq_len=4,
        bilstm_epochs=bilstm_epochs,
        save_artifacts=save_main_artifacts,
    )
    ens_preds = ens.predict_dataframe(df_te, seq_len=4)
    for k in ["random_forest", "xgboost", "lightgbm", "catboost", "bilstm_attention", "stacking_4", "stacking_5"]:
        preds[k] = ens_preds[k]

    # Metrics for all 14 models (also compute calibrated probability for stacking_5)
    model_order = [
        "mean_baseline", "persistence_baseline", "linear_regression", "ridge_regression",
        "decision_tree", "random_forest", "xgboost", "lightgbm", "catboost",
        "lstm", "bilstm", "bilstm_attention", "stacking_4", "stacking_5",
    ]
    metrics_out: Dict[str, Any] = {}
    for m in model_order:
        yp = preds[m]
        reg = compute_regression_metrics(y_te, yp)
        cal_prob = ens.calibrator.predict_proba(yp, method="isotonic") if m == "stacking_5" else None
        cls = compute_classification_metrics(y_te, yp, threshold=6.0, y_prob_risk=cal_prob)
        metrics_out[m] = {**reg, **cls, "n_test_samples": len(y_te)}

    # Mature-window slice (history >= 4, sem >= 4) comparison
    mature_mask = df_te["semester"].values >= 4
    mature_metrics = {}
    for m in ["xgboost", "bilstm", "bilstm_attention", "stacking_4", "stacking_5"]:
        mature_metrics[m] = compute_regression_metrics(y_te[mature_mask], preds[m][mature_mask])

    return {
        "metrics": metrics_out,
        "mature_window_metrics": mature_metrics,
        "predictions": preds,
        "y_test": y_te,
        "test_student_ids": df_te["student_id"].values,
        "ens_summary": ens_summary,
        "ens_agent": ens,
        "conformal": ens.conformal.evaluate(y_te, preds["stacking_5"]),
        "calibration": ens.calibrator.evaluate(y_te, preds["stacking_5"]),
        "training_histories": {
            "lstm": lstm_hist.get("history", {}),
            "bilstm": bilstm_plain_hist.get("history", {}),
            "bilstm_attention": ens.bilstm_agent.history_ if ens.bilstm_agent else {},
        },
    }


def run_validation_protocols(df: pd.DataFrame, best_params: Dict[str, Any], seed: int = 42) -> List[Dict[str, Any]]:
    """Run Protocols A, B, C, D, E and return comparative protocol table."""
    rows: List[Dict[str, Any]] = []

    def eval_pair(df_tr_sub, df_va_sub, df_te_sub, protocol_name: str):
        ens = EnsemblePredictionAgent(include_bilstm=True, seed=seed)
        ens.fit_end_to_end(df_tr_sub, df_va_sub, best_params=best_params, n_splits=3, bilstm_epochs=15, save_artifacts=False)
        preds = ens.predict_dataframe(df_te_sub, seq_len=4)
        y_te = df_te_sub["next_sgpa"].values
        for m in ["xgboost", "bilstm_attention", "stacking_4", "stacking_5"]:
            reg = compute_regression_metrics(y_te, preds[m])
            cls = compute_classification_metrics(y_te, preds[m], threshold=6.0)
            rows.append({
                "Protocol": protocol_name,
                "Model": m,
                "N_Train": len(df_tr_sub),
                "N_Test": len(df_te_sub),
                "MAE": reg["mae"],
                "RMSE": reg["rmse"],
                "R2": reg["r2"],
                "TolAcc_050": reg["tolerance_acc_050"],
                "AtRisk_F1": cls["f1_score"],
                "ROC_AUC": cls["roc_auc"],
            })

    # Protocol A: Legacy 80/20 Random Row Holdout (with fold-only FE)
    tr_a, te_a = train_test_split(df, test_size=0.20, random_state=seed)
    tr_a2, va_a2 = train_test_split(tr_a, test_size=0.15, random_state=seed)
    eval_pair(tr_a2.reset_index(drop=True), va_a2.reset_index(drop=True), te_a.reset_index(drop=True), "Protocol A: Random Holdout (80/20)")

    # Protocol B: Student-Level Disjoint Holdout
    tr_b, va_b, te_b = split_student_disjoint(df, seed=seed)
    eval_pair(tr_b, va_b, te_b, "Protocol B: Student-Level Holdout (70/15/15)")

    # Protocol C: Chronological Holdout (Train sem <=4, Val sem=5, Test sem in {6,7})
    tr_c = df[df["semester"] <= 4].reset_index(drop=True)
    va_c = df[df["semester"] == 5].reset_index(drop=True)
    te_c = df[df["semester"] >= 6].reset_index(drop=True)
    eval_pair(tr_c, va_c, te_c, "Protocol C: Chronological Holdout (t<=4 -> t>=6)")

    # Protocol D: 5-Fold GroupKFold (Student_ID)
    gkf = GroupKFold(n_splits=5)
    fold_metrics = {m: [] for m in ["xgboost", "bilstm_attention", "stacking_4", "stacking_5"]}
    for f_i, (tr_i, te_i) in enumerate(gkf.split(df, groups=df["student_id"])):
        df_tr_d = df.iloc[tr_i].reset_index(drop=True)
        df_te_d = df.iloc[te_i].reset_index(drop=True)
        ens_d = EnsemblePredictionAgent(include_bilstm=True, seed=seed + f_i)
        ens_d.fit_end_to_end(df_tr_d, None, best_params=best_params, n_splits=3, bilstm_epochs=12, save_artifacts=False)
        preds_d = ens_d.predict_dataframe(df_te_d, seq_len=4)
        y_d = df_te_d["next_sgpa"].values
        for m in fold_metrics:
            reg = compute_regression_metrics(y_d, preds_d[m])
            cls = compute_classification_metrics(y_d, preds_d[m], threshold=6.0)
            fold_metrics[m].append((reg["mae"], reg["rmse"], reg["r2"], reg["tolerance_acc_050"], cls["f1_score"], cls["roc_auc"]))
    for m, vals in fold_metrics.items():
        arr = np.mean(vals, axis=0)
        rows.append({
            "Protocol": "Protocol D: 5-Fold GroupKFold (Student_ID)",
            "Model": m,
            "N_Train": int(len(df) * 0.8),
            "N_Test": int(len(df) * 0.2),
            "MAE": round(float(arr[0]), 4),
            "RMSE": round(float(arr[1]), 4),
            "R2": round(float(arr[2]), 4),
            "TolAcc_050": round(float(arr[3]), 4),
            "AtRisk_F1": round(float(arr[4]), 4),
            "ROC_AUC": round(float(arr[5]), 4),
        })

    # Protocol E: Rolling-Origin Temporal Validation (Cutoff T = 3, 4, 5, 6)
    for cutoff in [3, 4, 5, 6]:
        tr_e = df[df["semester"] < cutoff].reset_index(drop=True)
        te_e = df[df["semester"] == cutoff].reset_index(drop=True)
        eval_pair(tr_e, None, te_e, f"Protocol E: Rolling-Origin (Train t<{cutoff} -> Test t={cutoff})")

    return rows


def run_multi_horizon_experiment(df: pd.DataFrame, best_params: Dict[str, Any], seed: int = 42) -> List[Dict[str, Any]]:
    """
    Compare Recursive Multi-Step Forecasting vs Direct Multi-Horizon Forecasting
    from cutoff semester t=4 predicting semesters 5 (h=1), 6 (h=2), and 7 (h=3).
    """
    # Build wide target table per student for semesters 4 -> (5, 6, 7)
    piv = df.pivot(index="student_id", columns="semester", values="sgpa")
    # Ensure semesters 5, 6, 7 exist; note sem 7's next_sgpa is sem 8
    piv_next7 = df[df["semester"] == 7].set_index("student_id")["next_sgpa"]
    piv[8] = piv_next7
    valid_sids = piv.dropna(subset=[4, 5, 6, 7]).index.values

    df_sub = df[df["student_id"].isin(valid_sids)].copy()
    gss = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed)
    unique_sids = np.array(valid_sids)
    rng = np.random.RandomState(seed)
    perm = rng.permutation(len(unique_sids))
    n_tr = int(0.70 * len(unique_sids))
    n_va = int(0.15 * len(unique_sids))
    tr_sids = set(unique_sids[perm[:n_tr]])
    va_sids = set(unique_sids[perm[n_tr:n_tr + n_va]])
    te_sids = set(unique_sids[perm[n_tr + n_va:]])

    # 1. Recursive: train single-step XGBoost & BiLSTM on train students' semesters 1..7 -> predict sem 5, then roll using predicted sgpa -> sem 6 -> sem 7
    df_tr_full = df_sub[df_sub["student_id"].isin(tr_sids)].reset_index(drop=True)
    df_va_full = df_sub[df_sub["student_id"].isin(va_sids)].reset_index(drop=True)
    df_te_full = df_sub[df_sub["student_id"].isin(te_sids)].reset_index(drop=True)

    ens = EnsemblePredictionAgent(include_bilstm=True, seed=seed)
    ens.fit_end_to_end(df_tr_full, df_va_full, best_params=best_params, n_splits=3, bilstm_epochs=15, save_artifacts=False)

    # Start recursive rollout from semester 4 snapshot of test students
    cur_df = df_te_full[df_te_full["semester"] == 4].sort_values("student_id").reset_index(drop=True)
    y_true_h = {
        1: cur_df["next_sgpa"].values,
        2: df_te_full[df_te_full["semester"] == 5].sort_values("student_id")["next_sgpa"].values,
        3: df_te_full[df_te_full["semester"] == 6].sort_values("student_id")["next_sgpa"].values,
    }

    rows: List[Dict[str, Any]] = []
    # Recursive roll forward over horizons 1, 2, 3 using stacking_5
    roll_hist = df_te_full[df_te_full["student_id"].isin(te_sids) & (df_te_full["semester"] <= 4)].copy()
    rec_preds = {}
    for h in [1, 2, 3]:
        target_sem = 4 + h
        p_all = ens.predict_dataframe(roll_hist, seq_len=4)["stacking_5"]
        mask_cur = roll_hist["semester"].values == (3 + h)
        p_h = p_all[mask_cur]
        # Align order by student_id
        sids_cur = roll_hist.loc[mask_cur, "student_id"].values
        order = np.argsort(sids_cur)
        p_h = p_h[order]
        rec_preds[h] = p_h

        reg = compute_regression_metrics(y_true_h[h], p_h)
        rows.append({"Strategy": "Recursive (Stacking-5)", "Horizon": f"h={h} (Sem {target_sem})", **reg})

        if h < 3:
            # Append synthetic next step using predicted SGPA (zero future leakage)
            last_rows = roll_hist[mask_cur].sort_values("student_id").copy()
            next_rows = last_rows.copy()
            next_rows["semester"] = 4 + h
            next_rows["prev_sgpa"] = last_rows["sgpa"].values
            next_rows["prev_cgpa"] = last_rows["cgpa"].values
            next_rows["sgpa"] = p_h
            # Update causal cgpa
            n_s = 4 + h
            next_rows["cgpa"] = ((last_rows["cgpa"].values * (n_s - 1)) + p_h) / n_s
            roll_hist = pd.concat([roll_hist, next_rows], ignore_index=True)

    # 2. Direct Multi-Horizon BiLSTM-Attention (input seq sem 1..4 -> output vector [sgpa_5, sgpa_6, sgpa_7])
    fe_dir = FeatureEngineeringAgent()
    tr_seq_df = df_tr_full[df_tr_full["semester"] <= 4].reset_index(drop=True)
    va_seq_df = df_va_full[df_va_full["semester"] <= 4].reset_index(drop=True)
    te_seq_df = df_te_full[df_te_full["semester"] <= 4].reset_index(drop=True)

    r_tr = fe_dir.run(tr_seq_df, fit=True, generate_seqs=True, seq_len=4)
    r_va = fe_dir.transform(va_seq_df, generate_seqs=True, seq_len=4)
    r_te = fe_dir.transform(te_seq_df, generate_seqs=True, seq_len=4)

    def get_dir_xy(sub_full, seq_res, base_df):
        mask4 = base_df["semester"].values == 4
        X_s = seq_res["X_sequences"][mask4]
        sids = base_df.loc[mask4, "student_id"].values
        y_mat = np.column_stack([
            sub_full[sub_full["semester"] == 4].set_index("student_id").loc[sids, "next_sgpa"].values,
            sub_full[sub_full["semester"] == 5].set_index("student_id").loc[sids, "next_sgpa"].values,
            sub_full[sub_full["semester"] == 6].set_index("student_id").loc[sids, "next_sgpa"].values,
        ])
        return X_s, y_mat

    X_d_tr, Y_d_tr = get_dir_xy(df_tr_full, r_tr, tr_seq_df)
    X_d_va, Y_d_va = get_dir_xy(df_va_full, r_va, va_seq_df)
    X_d_te, Y_d_te = get_dir_xy(df_te_full, r_te, te_seq_df)

    fa_dir = ForecastingAgent(arch="direct_multi_horizon")
    fa_dir.train(X_d_tr, Y_d_tr, X_val_seq=X_d_va, y_val=Y_d_va, epochs=25, batch_size=64, save_model_flag=False, seed=seed)
    dir_preds = fa_dir.predict_sequences(X_d_te)

    for idx_h, h in enumerate([1, 2, 3]):
        reg = compute_regression_metrics(Y_d_te[:, idx_h], dir_preds[:, idx_h])
        rows.append({"Strategy": "Direct Multi-Horizon (BiLSTM-Attn)", "Horizon": f"h={h} (Sem {4+h})", **reg})

    return rows


def run_uci_external_validation(project_root: str, seed: int = 42) -> List[Dict[str, Any]]:
    """
    Independent Real-World Validation on UCI Student Performance Dataset (Cortez & Silva 2008).
    Reports separate results for:
      - Sequential period forecasting (G1, G2 + background -> G3)
      - Early-risk prediction (without G1, G2)
    """
    from sklearn.preprocessing import StandardScaler, OneHotEncoder
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.ensemble import RandomForestRegressor
    import xgboost as xgb
    import lightgbm as lgb
    from catboost import CatBoostRegressor

    rows: List[Dict[str, Any]] = []
    base_dir = os.path.join(project_root, "research_outputs/external_data/uci_student_performance")

    for subj, fname in [("Math (student-mat)", "student-mat.csv"), ("Portuguese (student-por)", "student-por.csv")]:
        fpath = os.path.join(base_dir, fname)
        df = pd.read_csv(fpath, sep=";")
        y = df["G3"].values.astype(float)

        for setting, drop_cols in [
            ("Sequential (with G1, G2)", ["G3"]),
            ("Early-Warning (no G1, G2)", ["G1", "G2", "G3"]),
        ]:
            X_df = df.drop(columns=drop_cols)
            cat_cols = X_df.select_dtypes(include=["object", "string"]).columns.tolist()
            num_cols = [c for c in X_df.columns if c not in cat_cols]

            kf = KFold(n_splits=5, shuffle=True, random_state=seed)
            model_preds: Dict[str, np.ndarray] = {}
            y_all = np.zeros_like(y)

            builders = {
                "Ridge": lambda: Ridge(alpha=10.0),
                "Random Forest": lambda: RandomForestRegressor(n_estimators=200, max_depth=8, random_state=seed, n_jobs=-1),
                "XGBoost": lambda: xgb.XGBRegressor(n_estimators=150, max_depth=4, learning_rate=0.05, random_state=seed, verbosity=0),
                "LightGBM": lambda: lgb.LGBMRegressor(n_estimators=150, max_depth=4, learning_rate=0.05, random_state=seed, verbose=-1),
                "CatBoost": lambda: CatBoostRegressor(iterations=200, depth=4, learning_rate=0.05, random_seed=seed, verbose=0),
            }
            oof_dict = {k: np.zeros_like(y) for k in builders}

            for tr_i, te_i in kf.split(X_df, y):
                prep = ColumnTransformer([
                    ("num", StandardScaler(), num_cols),
                    ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat_cols),
                ])
                X_tr_p = prep.fit_transform(X_df.iloc[tr_i])
                X_te_p = prep.transform(X_df.iloc[te_i])
                y_tr_f = y[tr_i]
                y_all[te_i] = y[te_i]

                for name, bfn in builders.items():
                    m = bfn()
                    m.fit(X_tr_p, y_tr_f)
                    oof_dict[name][te_i] = np.clip(m.predict(X_te_p), 0.0, 20.0)

            # 4-model tree Ridge stack via nested KFold on oof_dict
            tree_cols = ["Random Forest", "XGBoost", "LightGBM", "CatBoost"]
            meta_oof = np.zeros_like(y)
            stack_mat = np.column_stack([oof_dict[c] for c in tree_cols])
            for tr_i, te_i in kf.split(stack_mat, y):
                rm = Ridge(alpha=5.0).fit(stack_mat[tr_i], y[tr_i])
                meta_oof[te_i] = np.clip(rm.predict(stack_mat[te_i]), 0.0, 20.0)
            oof_dict["Tree Ridge Stack"] = meta_oof

            for m_name, y_p in oof_dict.items():
                reg = compute_regression_metrics(y_all, y_p)
                cls = compute_classification_metrics(y_all, y_p, threshold=10.0)
                rows.append({
                    "Dataset": subj,
                    "Setting": setting,
                    "N": len(df),
                    "Model": m_name,
                    "MAE_0_20": reg["mae"],
                    "RMSE_0_20": reg["rmse"],
                    "R2": reg["r2"],
                    "AtRisk_ClsAcc(G3<10)": cls["cls_accuracy"],
                    "AtRisk_F1": cls["f1_score"],
                    "ROC_AUC": cls["roc_auc"],
                })

    return rows
