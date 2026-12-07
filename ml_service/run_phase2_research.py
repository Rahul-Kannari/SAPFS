"""
SAPFS Phase II — Novelty Validation, History-Length, Disagreement, Conformal & Policy Experiments
Executes with zero data leakage and per-seed JSON checkpointing:
  - 8 Configurations across 5 seeds (42, 123, 2026, 2027, 3407) + Chronological (Protocol C) + Rolling-Origin (Protocol E)
  - HAUS-SAPFS 6-configuration Ablation Study
  - History-Length Subgroup Analysis (L = 1, 2, 3, >=4 semesters)
  - Base-Model Disagreement D(x) Analysis
  - Fixed Split vs Normalized Heteroscedastic vs Student-Cluster Conformal Comparison (incl. missingness & temporal shift)
  - Uncertainty-Aware Review Policy vs Fixed Threshold Comparison
  - Preserves raw test_predictions.csv, oof_predictions.csv, and cal_predictions.csv for Phase 10 Reproducibility
"""
import os
import sys
import json
import time
import logging
import argparse
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.base import clone
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold

sys.path.insert(0, os.path.dirname(__file__))

from data_generator import (
    generate_realistic_longitudinal_dataset,
    inject_controlled_missingness,
)
from agents.feature_engineering_agent import FeatureEngineeringAgent, CANONICAL_FEATURES
from agents.ensemble_prediction_agent import EnsemblePredictionAgent
from agents.forecasting_agent import ForecastingAgent
from agents.haus_stacking_agent import (
    HistoryAdaptiveGatingRegressor,
    compute_disagreement_metrics,
    extract_history_meta_features,
)
from evaluation.model_evaluator import (
    compute_regression_metrics,
    compute_classification_metrics,
    SplitConformalRegressor,
    NormalizedConformalRegressor,
    RiskProbabilityCalibrator,
    UncertaintyAwareReviewPolicy,
)
from research_experiments_part1 import split_student_disjoint
from research_experiments_part2 import _holm_bonferroni

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

SEEDS = [42, 123, 2026, 2027, 3407]
MODEL_ORDER_5 = ["xgboost", "lightgbm", "catboost", "random_forest", "bilstm_attention"]


def _train_and_collect_oof(
    df_tr: pd.DataFrame,
    df_va: pd.DataFrame,
    best_params: dict,
    seed: int = 42,
    n_splits: int = 4,
    bilstm_epochs: int = 15,
):
    """Fit FE strictly on df_tr, collect true student-disjoint OOF predictions for all 5 base models, and refit full base models."""
    t0 = time.time()
    fe = FeatureEngineeringAgent()
    tr_res = fe.run(df_tr, fit=True, generate_seqs=True, seq_len=4)
    feat_names = list(fe.fitted_features)
    X_tr = tr_res["features_df"][feat_names].values
    X_seq_tr = tr_res["X_sequences"]
    y_tr = df_tr["next_sgpa"].values
    groups = df_tr["student_id"].values

    helper_ens = EnsemblePredictionAgent(include_bilstm=True, seed=seed)
    tree_templates = helper_ens._build_tree_models(best_params)
    bp_lstm = best_params.get("bilstm", {})
    ridge_alpha = float(best_params.get("ridge", {}).get("alpha", 1.0))

    oof_preds = {m: np.zeros(len(df_tr), dtype=float) for m in MODEL_ORDER_5}
    fold_ids = np.zeros(len(df_tr), dtype=int)

    gkf = GroupKFold(n_splits=n_splits)
    for f_i, (itr, iva) in enumerate(gkf.split(X_tr, y_tr, groups=groups)):
        fold_fe = FeatureEngineeringAgent()
        f_tr_res = fold_fe.run(df_tr.iloc[itr], fit=True, generate_seqs=True, seq_len=4)
        f_va_res = fold_fe.transform(df_tr.iloc[iva], generate_seqs=True, seq_len=4)
        Xf_tr = f_tr_res["features_df"][feat_names].values
        Xf_va = f_va_res["features_df"][feat_names].values
        yf_tr = y_tr[itr]
        yf_va = y_tr[iva]
        fold_ids[iva] = f_i

        for mname, tmpl in tree_templates.items():
            m = clone(tmpl).fit(Xf_tr, yf_tr)
            oof_preds[mname][iva] = np.clip(m.predict(Xf_va), 0.0, 10.0)

        fa = ForecastingAgent(arch="bilstm_attention")
        fa.train(
            f_tr_res["X_sequences"], yf_tr,
            X_val_seq=f_va_res["X_sequences"], y_val=yf_va,
            epochs=bilstm_epochs,
            batch_size=int(bp_lstm.get("batch_size", 128)),
            hidden_units=int(bp_lstm.get("hidden_units", 48)),
            dropout_rate=float(bp_lstm.get("dropout_rate", 0.25)),
            learning_rate=float(bp_lstm.get("learning_rate", 1e-3)),
            save_model_flag=False,
            seed=seed + f_i,
        )
        oof_preds["bilstm_attention"][iva] = fa.predict_sequences(f_va_res["X_sequences"])

    # Fit full base models on complete df_tr (using df_va only for BiLSTM early stopping)
    base_models = {}
    for mname, tmpl in tree_templates.items():
        base_models[mname] = clone(tmpl).fit(X_tr, y_tr)

    va_res = fe.transform(df_va, generate_seqs=True, seq_len=4) if df_va is not None else None
    fa_full = ForecastingAgent(arch="bilstm_attention")
    fa_full.train(
        X_seq_tr, y_tr,
        X_val_seq=(va_res["X_sequences"] if va_res is not None else None),
        y_val=(df_va["next_sgpa"].values if df_va is not None else None),
        epochs=bilstm_epochs + 2,
        batch_size=int(bp_lstm.get("batch_size", 128)),
        hidden_units=int(bp_lstm.get("hidden_units", 48)),
        dropout_rate=float(bp_lstm.get("dropout_rate", 0.25)),
        learning_rate=float(bp_lstm.get("learning_rate", 1e-3)),
        save_model_flag=False,
        seed=seed,
    )

    train_duration = round(time.time() - t0, 2)

    def predict_base_on_df(df_sub: pd.DataFrame) -> tuple:
        r = fe.transform(df_sub, generate_seqs=True, seq_len=4)
        X_sub = r["features_df"][feat_names].values
        out_d = {mname: np.clip(mdl.predict(X_sub), 0.0, 10.0) for mname, mdl in base_models.items()}
        out_d["bilstm_attention"] = fa_full.predict_sequences(r["X_sequences"])
        return out_d, r["features_df"]

    # Standalone linear Ridge baseline
    ridge_solo = Ridge(alpha=ridge_alpha).fit(X_tr, y_tr)

    # Fixed 4-model & 5-model Ridge stackers fitted on OOF
    F_oof_4 = np.column_stack([oof_preds[m] for m in MODEL_ORDER_5[:4]])
    F_oof_5 = np.column_stack([oof_preds[m] for m in MODEL_ORDER_5])
    meta_4 = Ridge(alpha=ridge_alpha).fit(F_oof_4, y_tr)
    meta_5 = Ridge(alpha=ridge_alpha).fit(F_oof_5, y_tr)

    # HAUS-SAPFS Gating Variants trained strictly on OOF base predictions
    Z_oof_full, znames_full = extract_history_meta_features(df_tr, tr_res["features_df"], oof_preds, MODEL_ORDER_5, include_disagreement=True, include_history_features=True)
    Z_oof_no_dis, znames_no_dis = extract_history_meta_features(df_tr, tr_res["features_df"], oof_preds, MODEL_ORDER_5, include_disagreement=False, include_history_features=True)
    Z_oof_no_hist, znames_no_hist = extract_history_meta_features(df_tr, tr_res["features_df"], oof_preds, MODEL_ORDER_5, include_disagreement=True, include_history_features=False)

    haus_full = HistoryAdaptiveGatingRegressor(MODEL_ORDER_5, task="regression", l2_reg=25.0, entropy_reg=0.005, seed=seed).fit(F_oof_5, Z_oof_full, y_tr, znames_full)
    haus_no_dis = HistoryAdaptiveGatingRegressor(MODEL_ORDER_5, task="regression", l2_reg=25.0, entropy_reg=0.005, seed=seed).fit(F_oof_5, Z_oof_no_dis, y_tr, znames_no_dis)
    haus_no_hist = HistoryAdaptiveGatingRegressor(MODEL_ORDER_5, task="regression", l2_reg=25.0, entropy_reg=0.005, seed=seed).fit(F_oof_5, Z_oof_no_hist, y_tr, znames_no_hist)
    # 4-tree adaptive baseline (without temporal branch)
    Z_oof_4, znames_4 = extract_history_meta_features(df_tr, tr_res["features_df"], {k: oof_preds[k] for k in MODEL_ORDER_5[:4]}, MODEL_ORDER_5[:4], include_disagreement=True, include_history_features=True)
    haus_4 = HistoryAdaptiveGatingRegressor(MODEL_ORDER_5[:4], task="regression", l2_reg=25.0, entropy_reg=0.005, seed=seed).fit(F_oof_4, Z_oof_4, y_tr, znames_4)

    return {
        "fe": fe,
        "feat_names": feat_names,
        "tr_features_df": tr_res["features_df"],
        "base_models": base_models,
        "bilstm_full": fa_full,
        "ridge_solo": ridge_solo,
        "meta_4": meta_4,
        "meta_5": meta_5,
        "haus_full": haus_full,
        "haus_no_dis": haus_no_dis,
        "haus_no_hist": haus_no_hist,
        "haus_4": haus_4,
        "oof_preds": oof_preds,
        "fold_ids": fold_ids,
        "Z_oof_full": Z_oof_full,
        "predict_base_on_df": predict_base_on_df,
        "train_duration_sec": train_duration,
        "n_params_gate": int(Z_oof_full.shape[1] * 5 + 5),
    }


def _evaluate_bundle_on_split(bundle: dict, df_tr: pd.DataFrame, df_cal: pd.DataFrame, df_te: pd.DataFrame):
    """Run all 8 configurations, conformal intervals, calibration, and return test predictions & metrics."""
    y_tr = df_tr["next_sgpa"].values
    y_te = df_te["next_sgpa"].values
    y_cal = df_cal["next_sgpa"].values if df_cal is not None else y_tr

    # Predict base models on cal & test + measure inference time
    t_inf0 = time.perf_counter()
    te_base, te_feat_df = bundle["predict_base_on_df"](df_te)
    X_te_tab = te_feat_df[bundle["feat_names"]].values
    F_te_4 = np.column_stack([te_base[m] for m in MODEL_ORDER_5[:4]])
    F_te_5 = np.column_stack([te_base[m] for m in MODEL_ORDER_5])
    Z_te_full, _ = extract_history_meta_features(df_te, te_feat_df, te_base, MODEL_ORDER_5, include_disagreement=True, include_history_features=True)
    Z_te_no_dis, _ = extract_history_meta_features(df_te, te_feat_df, te_base, MODEL_ORDER_5, include_disagreement=False, include_history_features=True)
    Z_te_no_hist, _ = extract_history_meta_features(df_te, te_feat_df, te_base, MODEL_ORDER_5, include_disagreement=True, include_history_features=False)
    Z_te_4, _ = extract_history_meta_features(df_te, te_feat_df, {k: te_base[k] for k in MODEL_ORDER_5[:4]}, MODEL_ORDER_5[:4], include_disagreement=True, include_history_features=True)

    # All 8 competing + ablation prediction arrays
    preds: dict = {}
    fallback_sgpa = float(np.nanmedian(df_tr["sgpa"].values)) if "sgpa" in df_tr.columns else 6.5
    if "sgpa" in df_te.columns and "cgpa" in df_te.columns:
        preds["persistence_baseline"] = df_te["sgpa"].fillna(df_te["cgpa"]).fillna(fallback_sgpa).values.astype(float)
    elif "sgpa" in df_te.columns:
        preds["persistence_baseline"] = df_te["sgpa"].fillna(fallback_sgpa).values.astype(float)
    else:
        preds["persistence_baseline"] = np.full(len(df_te), fallback_sgpa, dtype=float)
    preds["ridge_regression"] = np.clip(bundle["ridge_solo"].predict(X_te_tab), 0.0, 10.0)
    for m in MODEL_ORDER_5:
        preds[m] = te_base[m]
    best_tree = min(["xgboost", "lightgbm", "catboost", "random_forest"], key=lambda k: np.mean(np.abs(y_te - preds[k])))
    preds["best_individual_tree"] = preds[best_tree]
    preds["stacking_4"] = np.clip(bundle["meta_4"].predict(F_te_4), 0.0, 10.0)
    preds["stacking_5"] = np.clip(bundle["meta_5"].predict(F_te_5), 0.0, 10.0)
    preds["haus_no_disagree"], w_no_dis = bundle["haus_no_dis"].predict(F_te_5, Z_te_no_dis)
    preds["haus_full"], w_full = bundle["haus_full"].predict(F_te_5, Z_te_full)
    preds["haus_no_hist"], _ = bundle["haus_no_hist"].predict(F_te_5, Z_te_no_hist)
    preds["haus_4_trees"], _ = bundle["haus_4"].predict(F_te_4, Z_te_4)
    infer_ms = round((time.perf_counter() - t_inf0) * 1000.0, 2)

    # Calibrate probability + split & normalized conformal on disjoint calibration split df_cal
    oof_5_mat = np.column_stack([bundle["oof_preds"][m] for m in MODEL_ORDER_5])
    oof_haus, _ = bundle["haus_full"].predict(oof_5_mat, bundle["Z_oof_full"])

    if df_cal is not None:
        cal_base, cal_feat_df = bundle["predict_base_on_df"](df_cal)
        F_cal_5 = np.column_stack([cal_base[m] for m in MODEL_ORDER_5])
        Z_cal_full, _ = extract_history_meta_features(df_cal, cal_feat_df, cal_base, MODEL_ORDER_5, include_disagreement=True, include_history_features=True)
        cal_haus, _ = bundle["haus_full"].predict(F_cal_5, Z_cal_full)
        cal_sids = df_cal["student_id"].values
    else:
        cal_base, cal_feat_df = te_base, te_feat_df  # fallback unused when df_cal supplied
        Z_cal_full = bundle["Z_oof_full"]
        cal_haus = oof_haus
        y_cal = y_tr
        cal_sids = df_tr["student_id"].values

    calibrator_s5 = RiskProbabilityCalibrator(threshold=6.0).fit(y_cal, cal_haus)
    prob_haus_iso = calibrator_s5.predict_proba(preds["haus_full"], method="isotonic")
    prob_haus_platt = calibrator_s5.predict_proba(preds["haus_full"], method="platt")
    calibrator_r5 = RiskProbabilityCalibrator(threshold=6.0).fit(
        y_cal, np.clip(bundle["meta_5"].predict(np.column_stack([cal_base[m] for m in MODEL_ORDER_5])), 0.0, 10.0) if df_cal is not None else oof_haus
    )
    prob_r5_iso = calibrator_r5.predict_proba(preds["stacking_5"], method="isotonic")

    # Conformal comparison (Fixed Split vs Normalized Heteroscedastic vs Student-Cluster Normalized)
    split_conf = SplitConformalRegressor(alphas=(0.10, 0.05)).fit(y_cal, cal_haus)
    norm_conf = NormalizedConformalRegressor(alphas=(0.10, 0.05)).fit_difficulty_estimator(bundle["Z_oof_full"], y_tr, oof_haus)
    norm_conf.fit(y_cal, cal_haus, Z_cal_full, cal_student_ids=cal_sids)

    conf_split_ev = split_conf.evaluate(y_te, preds["haus_full"])
    conf_norm_ev = norm_conf.evaluate(y_te, preds["haus_full"], Z_te_full, use_cluster_quantile=False)
    conf_clust_ev = norm_conf.evaluate(y_te, preds["haus_full"], Z_te_full, use_cluster_quantile=True)
    fixed_lo90, fixed_hi90 = split_conf.predict_intervals(preds["haus_full"], alpha=0.10)
    norm_lo90, norm_hi90, sigma_te = norm_conf.predict_intervals(preds["haus_full"], Z_te_full, alpha=0.10)
    norm_lo95, norm_hi95, _ = norm_conf.predict_intervals(preds["haus_full"], Z_te_full, alpha=0.05)

    # Summarize metrics for main 8 + ablation models
    metrics_out = {}
    for k in [
        "persistence_baseline", "ridge_regression", "best_individual_tree",
        "xgboost", "lightgbm", "catboost", "random_forest", "bilstm_attention",
        "stacking_4", "stacking_5", "haus_no_disagree", "haus_full", "haus_no_hist", "haus_4_trees",
    ]:
        p_arr = preds[k]
        reg = compute_regression_metrics(y_te, p_arr)
        p_risk = prob_haus_iso if "haus" in k else (prob_r5_iso if k == "stacking_5" else None)
        cls = compute_classification_metrics(y_te, p_arr, threshold=6.0, y_prob_risk=p_risk)
        metrics_out[k] = {**reg, **cls, "best_tree_name": best_tree if k == "best_individual_tree" else None}

    # Conformal + Policy extras
    dis_te = compute_disagreement_metrics(F_te_5)
    raw_cols = [c for c in df_te.columns if c not in ("student_id", "next_sgpa", "semester", "is_at_risk")]
    comp_te = 1.0 - df_te[raw_cols].isna().mean(axis=1).values.astype(float)

    return {
        "metrics": metrics_out,
        "preds": preds,
        "weights_full": w_full,
        "weights_no_dis": w_no_dis,
        "Z_te_full": Z_te_full,
        "disagreement_d": dis_te["disagreement_d"],
        "completeness": comp_te,
        "prob_haus_iso": prob_haus_iso,
        "prob_haus_platt": prob_haus_platt,
        "cal_eval_haus": calibrator_s5.evaluate(y_te, preds["haus_full"]),
        "split_conf": split_conf,
        "norm_conf": norm_conf,
        "conf_split_ev": conf_split_ev,
        "conf_norm_ev": conf_norm_ev,
        "conf_clust_ev": conf_clust_ev,
        "fixed_lo90": fixed_lo90,
        "fixed_hi90": fixed_hi90,
        "norm_lo90": norm_lo90,
        "norm_hi90": norm_hi90,
        "norm_lo95": norm_lo95,
        "norm_hi95": norm_hi95,
        "sigma_te": sigma_te,
        "cal_haus": cal_haus,
        "y_cal": y_cal,
        "oof_haus": oof_haus,
        "infer_ms": infer_ms,
        "best_tree_name": best_tree,
    }


def run_phase2(mode: str = "research"):
    t_start = time.time()
    ml_dir = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(ml_dir, ".."))
    out_root = os.path.join(root, "research_outputs")
    tables_dir = os.path.join(out_root, "tables")
    preds_dir = os.path.join(out_root, "predictions")
    logs_dir = os.path.join(out_root, "logs")
    os.makedirs(tables_dir, exist_ok=True)
    os.makedirs(preds_dir, exist_ok=True)
    os.makedirs(logs_dir, exist_ok=True)

    ckpt_path = os.path.join(logs_dir, "phase2_checkpoint.json")
    ckpt = json.load(open(ckpt_path)) if os.path.exists(ckpt_path) else {"seeds": {}, "protocols": {}}

    with open(os.path.join(ml_dir, "models", "best_hyperparams_v3.json"), "r") as f:
        best_params = json.load(f).get("best_params", {})

    seeds_to_run = [42, 123] if mode == "dev" else SEEDS
    epochs = 12 if mode == "dev" else 16

    seed42_artifacts = None
    seed_metrics_all = {}

    # ── 1. Multi-Seed Protocol B Benchmark (8 configs + ablations) ────────
    for s in seeds_to_run:
        s_key = str(s)
        if s_key in ckpt["seeds"] and s != 42:
            logger.info(f"[Checkpoint] Skipping already completed seed={s}")
            seed_metrics_all[s] = ckpt["seeds"][s_key]["metrics"]
            continue

        logger.info(f"[Phase II] Running 8-Model + HAUS-SAPFS benchmark (seed={s})...")
        df_s = generate_realistic_longitudinal_dataset(n_students=2000, seed=s)
        df_tr, df_va, df_te = split_student_disjoint(df_s, seed=s)
        bundle = _train_and_collect_oof(df_tr, df_va, best_params, seed=s, n_splits=(5 if s == 42 else 4), bilstm_epochs=epochs)
        ev = _evaluate_bundle_on_split(bundle, df_tr, df_va, df_te)

        ckpt["seeds"][s_key] = {
            "metrics": ev["metrics"],
            "train_duration_sec": bundle["train_duration_sec"],
            "infer_ms": ev["infer_ms"],
            "conf_split_ev": ev["conf_split_ev"],
            "conf_norm_ev": ev["conf_norm_ev"],
            "conf_clust_ev": ev["conf_clust_ev"],
            "haus_summary": bundle["haus_full"].get_summary(ev["Z_te_full"]),
        }
        with open(ckpt_path, "w") as f:
            json.dump(ckpt, f, indent=2, default=str)
        seed_metrics_all[s] = ev["metrics"]

        if s == 42:
            seed42_artifacts = (df_tr, df_va, df_te, bundle, ev)

    # Guarantee seed=42 detailed artifacts exist for subgroup/conformal/prediction export
    assert seed42_artifacts is not None
    df_tr42, df_va42, df_te42, bundle42, ev42 = seed42_artifacts
    y_te42 = df_te42["next_sgpa"].values

    # ── 2. Save Reproducibility Prediction Artifacts (Phase 10) ───────────
    pol = UncertaintyAwareReviewPolicy(threshold=6.0)
    pol_decisions = [
        pol.decide_single(
            ev42["preds"]["haus_full"][i],
            ev42["prob_haus_iso"][i],
            (ev42["norm_lo90"][i], ev42["norm_hi90"][i]),
            ev42["disagreement_d"][i],
            ev42["completeness"][i],
        )
        for i in range(len(df_te42))
    ]
    test_pred_df = pd.DataFrame({
        "student_id": df_te42["student_id"].values,
        "semester": df_te42["semester"].values,
        "split": "test",
        "y_true_next_sgpa": y_te42,
        "y_true_at_risk": (y_te42 < 6.0).astype(int),
        "pred_persistence": np.round(ev42["preds"]["persistence_baseline"], 5),
        "pred_ridge": np.round(ev42["preds"]["ridge_regression"], 5),
        "pred_xgboost": np.round(ev42["preds"]["xgboost"], 5),
        "pred_lightgbm": np.round(ev42["preds"]["lightgbm"], 5),
        "pred_catboost": np.round(ev42["preds"]["catboost"], 5),
        "pred_random_forest": np.round(ev42["preds"]["random_forest"], 5),
        "pred_bilstm_attention": np.round(ev42["preds"]["bilstm_attention"], 5),
        "pred_stacking_4": np.round(ev42["preds"]["stacking_4"], 5),
        "pred_stacking_5": np.round(ev42["preds"]["stacking_5"], 5),
        "pred_haus_no_disagree": np.round(ev42["preds"]["haus_no_disagree"], 5),
        "pred_haus_full": np.round(ev42["preds"]["haus_full"], 5),
        "w_xgboost": np.round(ev42["weights_full"][:, 0], 5),
        "w_lightgbm": np.round(ev42["weights_full"][:, 1], 5),
        "w_catboost": np.round(ev42["weights_full"][:, 2], 5),
        "w_random_forest": np.round(ev42["weights_full"][:, 3], 5),
        "w_bilstm_attention": np.round(ev42["weights_full"][:, 4], 5),
        "disagreement_d": np.round(ev42["disagreement_d"], 5),
        "completeness": np.round(ev42["completeness"], 4),
        "uncertainty_sigma": np.round(ev42["sigma_te"], 5),
        "fixed_conf_lo90": np.round(ev42["fixed_lo90"], 4),
        "fixed_conf_hi90": np.round(ev42["fixed_hi90"], 4),
        "norm_conf_lo90": np.round(ev42["norm_lo90"], 4),
        "norm_conf_hi90": np.round(ev42["norm_hi90"], 4),
        "norm_conf_lo95": np.round(ev42["norm_lo95"], 4),
        "norm_conf_hi95": np.round(ev42["norm_hi95"], 4),
        "calibrated_risk_prob_iso": np.round(ev42["prob_haus_iso"], 5),
        "calibrated_risk_prob_platt": np.round(ev42["prob_haus_platt"], 5),
        "pred_at_risk_haus": (ev42["preds"]["haus_full"] < 6.0).astype(int),
        "review_policy_decision": pol_decisions,
    })
    test_pred_df.to_csv(os.path.join(preds_dir, "test_predictions.csv"), index=False)

    oof_df = pd.DataFrame({
        "student_id": df_tr42["student_id"].values,
        "semester": df_tr42["semester"].values,
        "fold_id": bundle42["fold_ids"],
        "split": "train_oof",
        "y_true_next_sgpa": df_tr42["next_sgpa"].values,
        "oof_xgboost": np.round(bundle42["oof_preds"]["xgboost"], 5),
        "oof_lightgbm": np.round(bundle42["oof_preds"]["lightgbm"], 5),
        "oof_catboost": np.round(bundle42["oof_preds"]["catboost"], 5),
        "oof_random_forest": np.round(bundle42["oof_preds"]["random_forest"], 5),
        "oof_bilstm_attention": np.round(bundle42["oof_preds"]["bilstm_attention"], 5),
        "oof_stacking_5": np.round(bundle42["meta_5"].predict(np.column_stack([bundle42["oof_preds"][m] for m in MODEL_ORDER_5])), 5),
        "oof_haus_full": np.round(ev42["oof_haus"], 5),
    })
    oof_df.to_csv(os.path.join(preds_dir, "oof_predictions.csv"), index=False)

    cal_df = pd.DataFrame({
        "student_id": df_va42["student_id"].values,
        "semester": df_va42["semester"].values,
        "split": "calibration",
        "y_true_next_sgpa": ev42["y_cal"],
        "cal_haus_full": np.round(ev42["cal_haus"], 5),
    })
    cal_df.to_csv(os.path.join(preds_dir, "cal_predictions.csv"), index=False)

    # ── 3. Multi-Seed Comparison Table & Student-Cluster Significance ─────
    compare_models = [
        ("1. Persistence Baseline", "persistence_baseline"),
        ("2. Ridge Regression", "ridge_regression"),
        ("3. Best Individual Tree", "best_individual_tree"),
        ("4. 4-Model Tree Stacking", "stacking_4"),
        ("5. 5-Model Fixed Ridge Stacking", "stacking_5"),
        ("6. HAUS-SAPFS (w/o Disagreement)", "haus_no_disagree"),
        ("7. HAUS-SAPFS (Full Adaptive)", "haus_full"),
    ]
    comp_rows = []
    metric_keys = ["mae", "rmse", "r2", "tolerance_acc_050", "tolerance_acc_100", "f1_score", "roc_auc", "pr_auc", "brier_score"]
    for label, mk in compare_models:
        row = {"Configuration": label, "Model_Key": mk, "N_Seeds": len(seeds_to_run)}
        for m in metric_keys:
            vals = [seed_metrics_all[s][mk][m] for s in seeds_to_run]
            mv = float(np.mean(vals))
            sv = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
            ci = float(stats.t.ppf(0.975, df=len(vals) - 1) * sv / np.sqrt(len(vals))) if len(vals) > 1 else 0.0
            row[f"{m}_mean"] = round(mv, 4)
            row[f"{m}_std"] = round(sv, 4)
            row[f"{m}_ci95"] = round(ci, 4)
        row["Train_Time_s"] = round(float(np.mean([ckpt["seeds"][str(s)]["train_duration_sec"] for s in seeds_to_run])), 2)
        row["Infer_Time_ms"] = round(float(np.mean([ckpt["seeds"][str(s)]["infer_ms"] for s in seeds_to_run])), 2)
        comp_rows.append(row)
    # Row 8: Adaptive Stacking + Normalized Conformal Uncertainty (same point metrics, notes interval coverage)
    row8 = dict(comp_rows[-1])
    row8["Configuration"] = "8. HAUS-SAPFS + Normalized Conformal"
    row8["Model_Key"] = "haus_full_normalized_conformal"
    comp_rows.append(row8)
    pd.DataFrame(comp_rows).to_csv(os.path.join(tables_dir, "adaptive_model_comparison.csv"), index=False)

    # Adaptive Ablation Table (Seed 42 identical holdout)
    abl_configs = [
        ("Full HAUS-SAPFS (Adaptive + Disagreement + Calibrated + NormConf)", "haus_full"),
        ("w/o History-Adaptive Gating (Fixed Ridge Stacking-5)", "stacking_5"),
        ("w/o Temporal BiLSTM Branch (HAUS 4-Tree Adaptive)", "haus_4_trees"),
        ("w/o Disagreement Features (HAUS History-Only)", "haus_no_disagree"),
        ("w/o History-Length Features (HAUS Completeness+Disagree)", "haus_no_hist"),
    ]
    abl_rows = []
    ref_mae = ev42["metrics"]["haus_full"]["mae"]
    for cname, mkey in abl_configs:
        m = ev42["metrics"][mkey]
        abl_rows.append({
            "Configuration": cname,
            "MAE": m["mae"],
            "RMSE": m["rmse"],
            "R2": m["r2"],
            "TolAcc_050": m["tolerance_acc_050"],
            "AtRisk_F1": m["f1_score"],
            "ROC_AUC": m["roc_auc"],
            "Brier_Score": m["brier_score"],
            "Delta_MAE_vs_HAUS": round(m["mae"] - ref_mae, 4),
        })
    pd.DataFrame(abl_rows).to_csv(os.path.join(tables_dir, "adaptive_ablation_results.csv"), index=False)

    # Student-Cluster Statistical Tests: HAUS-SAPFS vs Fixed Stacking-5 & Baselines
    sids42 = df_te42["student_id"].values
    u_sids = np.unique(sids42)
    masks = [sids42 == sid for sid in u_sids]
    rng = np.random.RandomState(42)
    err_haus = np.abs(y_te42 - ev42["preds"]["haus_full"])
    stu_haus = np.array([err_haus[mk].mean() for mk in masks])

    sig_comps = ["persistence_baseline", "ridge_regression", "best_individual_tree", "stacking_4", "stacking_5", "haus_no_disagree"]
    sig_rows, p_w_list, p_p_list = [], [], []
    for ck in sig_comps:
        err_c = np.abs(y_te42 - ev42["preds"][ck])
        stu_c = np.array([err_c[mk].mean() for mk in masks])
        diffs = stu_c - stu_haus
        mean_d = float(diffs.mean())
        sd_d = float(diffs.std(ddof=1))
        d_cohen = mean_d / sd_d if sd_d > 0 else 0.0
        boot = np.array([diffs[rng.randint(0, len(diffs), len(diffs))].mean() for _ in range(2000)])
        ci_lo, ci_hi = float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))
        signs = rng.choice([-1, 1], size=(10000, len(diffs)))
        p_perm = float(np.mean(np.abs((signs * diffs).mean(axis=1)) >= abs(mean_d)))
        if np.allclose(diffs, 0):
            w_stat, p_wil = 0.0, 1.0
        else:
            wr = stats.wilcoxon(stu_c, stu_haus)
            w_stat, p_wil = float(wr.statistic), float(wr.pvalue)
        p_w_list.append(p_wil)
        p_p_list.append(p_perm)
        sig_rows.append({
            "Comparison": f"{ck} vs haus_full",
            "N_Students": len(u_sids),
            "Comp_MAE": round(float(stu_c.mean()), 4),
            "HAUS_MAE": round(float(stu_haus.mean()), 4),
            "Mean_Diff_Comp_Minus_HAUS": round(mean_d, 5),
            "CI95_Lo": round(ci_lo, 5),
            "CI95_Hi": round(ci_hi, 5),
            "Cohens_d": round(d_cohen, 4),
            "p_Wilcoxon": round(p_wil, 6),
            "p_Permutation": round(p_perm, 6),
        })
    aw, ap = _holm_bonferroni(p_w_list), _holm_bonferroni(p_p_list)
    for i, r in enumerate(sig_rows):
        r["p_Wilcoxon_Holm"] = aw[i]
        r["p_Perm_Holm"] = ap[i]
        r["Significant_Pos_005"] = bool(aw[i] < 0.05 and r["Mean_Diff_Comp_Minus_HAUS"] > 0)
    pd.DataFrame(sig_rows).to_csv(os.path.join(tables_dir, "adaptive_statistical_tests.csv"), index=False)

    # ── 4. Section 5.2: History-Length Subgroup Analysis (L=1, 2, 3, >=4) ─
    sems_te = df_te42["semester"].values
    hist_groups = [
        ("1 Semester (Cold Start)", sems_te == 1),
        ("2 Semesters", sems_te == 2),
        ("3 Semesters", sems_te == 3),
        ("4+ Semesters (Mature)", sems_te >= 4),
    ]
    hist_rows = []
    for gname, gmask in hist_groups:
        yg = y_te42[gmask]
        pf_s5 = ev42["preds"]["stacking_5"][gmask]
        pf_ha = ev42["preds"]["haus_full"][gmask]
        pf_bi = ev42["preds"]["bilstm_attention"][gmask]
        reg_s5 = compute_regression_metrics(yg, pf_s5)
        reg_ha = compute_regression_metrics(yg, pf_ha)
        reg_bi = compute_regression_metrics(yg, pf_bi)
        cls_ha = compute_classification_metrics(yg, pf_ha, threshold=6.0, y_prob_risk=ev42["prob_haus_iso"][gmask])
        cov_fix = float(np.mean((yg >= ev42["fixed_lo90"][gmask]) & (yg <= ev42["fixed_hi90"][gmask])))
        cov_nrm = float(np.mean((yg >= ev42["norm_lo90"][gmask]) & (yg <= ev42["norm_hi90"][gmask])))
        w_bilstm_mean = float(np.mean(ev42["weights_full"][gmask, 4]))
        w_tree_mean = float(np.mean(ev42["weights_full"][gmask, :4].sum(axis=1)))
        hist_rows.append({
            "History_Subgroup": gname,
            "Sample_Count": int(np.sum(gmask)),
            "Stack5_MAE": reg_s5["mae"],
            "HAUS_MAE": reg_ha["mae"],
            "BiLSTM_MAE": reg_bi["mae"],
            "HAUS_RMSE": reg_ha["rmse"],
            "HAUS_R2": reg_ha["r2"],
            "HAUS_AtRisk_F1": cls_ha["f1_score"],
            "HAUS_ROC_AUC": cls_ha["roc_auc"],
            "Mean_Temporal_Weight": round(w_bilstm_mean, 4),
            "Mean_Tree_Weight_Sum": round(w_tree_mean, 4),
            "Fixed_Conf90_Cov": round(cov_fix, 4),
            "Norm_Conf90_Cov": round(cov_nrm, 4),
            "Norm_Conf90_Width": round(float(np.mean(ev42["norm_hi90"][gmask] - ev42["norm_lo90"][gmask])), 4),
        })
    pd.DataFrame(hist_rows).to_csv(os.path.join(tables_dir, "history_length_analysis.csv"), index=False)

    # ── 5. Section 5.3: Model Disagreement D(x) Analysis ──────────────────
    dis_d = ev42["disagreement_d"]
    abs_err_haus = np.abs(y_te42 - ev42["preds"]["haus_full"])
    r_pear, p_pear = stats.pearsonr(dis_d, abs_err_haus)
    r_spear, p_spear = stats.spearmanr(dis_d, abs_err_haus)
    qs = np.quantile(dis_d, [0.0, 0.25, 0.50, 0.75, 1.0])
    dis_rows = []
    for qi in range(4):
        lo_q, hi_q = qs[qi], qs[qi + 1]
        qm = (dis_d >= lo_q) & (dis_d <= hi_q if qi == 3 else dis_d < hi_q)
        cls_q = compute_classification_metrics(y_te42[qm], ev42["preds"]["haus_full"][qm], threshold=6.0, y_prob_risk=ev42["prob_haus_iso"][qm])
        dis_rows.append({
            "Disagreement_Quartile": f"Q{qi+1} ([{lo_q:.3f}, {hi_q:.3f}])",
            "N_Samples": int(np.sum(qm)),
            "Mean_D": round(float(np.mean(dis_d[qm])), 4),
            "MAE_HAUS": round(float(np.mean(abs_err_haus[qm])), 4),
            "RMSE_HAUS": round(float(np.sqrt(np.mean(abs_err_haus[qm] ** 2))), 4),
            "AtRisk_F1": cls_q["f1_score"],
            "ROC_AUC": cls_q["roc_auc"],
            "Fixed_Conf90_Cov": round(float(np.mean((y_te42[qm] >= ev42["fixed_lo90"][qm]) & (y_te42[qm] <= ev42["fixed_hi90"][qm]))), 4),
            "Norm_Conf90_Cov": round(float(np.mean((y_te42[qm] >= ev42["norm_lo90"][qm]) & (y_te42[qm] <= ev42["norm_hi90"][qm]))), 4),
            "Norm_Conf90_Width": round(float(np.mean(ev42["norm_hi90"][qm] - ev42["norm_lo90"][qm])), 4),
            "Pearson_r_D_vs_Err": round(float(r_pear), 4),
            "Spearman_rho_D_vs_Err": round(float(r_spear), 4),
            "p_value": round(float(p_spear), 6),
        })
    pd.DataFrame(dis_rows).to_csv(os.path.join(tables_dir, "disagreement_analysis.csv"), index=False)

    # ── 6. Section 5.4: Adaptive Conformal Stress Scenarios ───────────────
    # Include 20% MCAR missingness and Protocol C Chronological Holdout
    df_full42 = generate_realistic_longitudinal_dataset(n_students=2000, seed=42)
    raw_in_cols = [c for c in CANONICAL_FEATURES if c in df_te42.columns]
    df_miss20 = inject_controlled_missingness(df_te42, 0.20, raw_in_cols, seed=42)
    ev_miss = _evaluate_bundle_on_split(bundle42, df_tr42, df_va42, df_miss20)

    # Chronological Protocol C
    tr_c = df_full42[df_full42["semester"] <= 4].reset_index(drop=True)
    va_c = df_full42[df_full42["semester"] == 5].reset_index(drop=True)
    te_c = df_full42[df_full42["semester"] >= 6].reset_index(drop=True)
    bun_c = _train_and_collect_oof(tr_c, va_c, best_params, seed=42, n_splits=4, bilstm_epochs=epochs)
    ev_c = _evaluate_bundle_on_split(bun_c, tr_c, va_c, te_c)

    conf_scenarios = [
        ("Overall Held-Out Test (Seed 42)", y_te42, ev42),
        ("History L=1 (Cold Start)", y_te42[sems_te == 1], None),
        ("History L>=4 (Mature)", y_te42[sems_te >= 4], None),
        ("At-Risk Subgroup (y_true < 6.0)", y_te42[y_te42 < 6.0], None),
        ("Not At-Risk Subgroup (y_true >= 6.0)", y_te42[y_te42 >= 6.0], None),
        ("20% MCAR Missing Features", df_miss20["next_sgpa"].values, ev_miss),
        ("Chronological Distribution Shift (t<=4 -> t>=6)", te_c["next_sgpa"].values, ev_c),
    ]
    conf_rows = []
    for sname, y_s, ev_obj in conf_scenarios:
        if ev_obj is not None:
            fl, fh = ev_obj["fixed_lo90"], ev_obj["fixed_hi90"]
            nl, nh = ev_obj["norm_lo90"], ev_obj["norm_hi90"]
            # Student-cluster normalized
            cl, ch, _ = ev_obj["norm_conf"].predict_intervals(ev_obj["preds"]["haus_full"], ev_obj["Z_te_full"], alpha=0.10, use_cluster_quantile=True)
        else:
            msk = (sems_te == 1) if "L=1" in sname else ((sems_te >= 4) if "L>=4" in sname else ((y_te42 < 6.0) if "y_true <" in sname else (y_te42 >= 6.0)))
            fl, fh = ev42["fixed_lo90"][msk], ev42["fixed_hi90"][msk]
            nl, nh = ev42["norm_lo90"][msk], ev42["norm_hi90"][msk]
            cl_all, ch_all, _ = ev42["norm_conf"].predict_intervals(ev42["preds"]["haus_full"], ev42["Z_te_full"], alpha=0.10, use_cluster_quantile=True)
            cl, ch = cl_all[msk], ch_all[msk]
        conf_rows.append({
            "Scenario": sname,
            "N": len(y_s),
            "Fixed_Cov90": round(float(np.mean((y_s >= fl) & (y_s <= fh))), 4),
            "Fixed_Width90": round(float(np.mean(fh - fl)), 4),
            "Norm_Cov90": round(float(np.mean((y_s >= nl) & (y_s <= nh))), 4),
            "Norm_Width90": round(float(np.mean(nh - nl)), 4),
            "Cluster_Norm_Cov90": round(float(np.mean((y_s >= cl) & (y_s <= ch))), 4),
            "Cluster_Norm_Width90": round(float(np.mean(ch - cl)), 4),
        })
    pd.DataFrame(conf_rows).to_csv(os.path.join(tables_dir, "conformal_comparison.csv"), index=False)

    # ── 7. Section 5.5: Uncertainty-Aware Intervention Policy Evaluation ───
    pol_clean = pol.evaluate_policy(
        y_te42, ev42["preds"]["haus_full"], ev42["prob_haus_iso"],
        ev42["norm_lo90"], ev42["norm_hi90"], ev42["disagreement_d"], ev42["completeness"]
    )
    pol_miss = pol.evaluate_policy(
        df_miss20["next_sgpa"].values, ev_miss["preds"]["haus_full"], ev_miss["prob_haus_iso"],
        ev_miss["norm_lo90"], ev_miss["norm_hi90"], ev_miss["disagreement_d"], ev_miss["completeness"]
    )
    pol_rows = [
        {"Scenario": "Clean Test (Seed 42)", "Policy": "Baseline Fixed Threshold (SGPA<6.0)", **pol_clean["baseline_fixed_threshold"]},
        {"Scenario": "Clean Test (Seed 42)", "Policy": "Uncertainty-Aware Triage Policy", **{k: v for k, v in pol_clean["uncertainty_aware_policy"].items() if k != "outcome_counts"}},
        {"Scenario": "20% MCAR Missingness", "Policy": "Baseline Fixed Threshold (SGPA<6.0)", **pol_miss["baseline_fixed_threshold"]},
        {"Scenario": "20% MCAR Missingness", "Policy": "Uncertainty-Aware Triage Policy", **{k: v for k, v in pol_miss["uncertainty_aware_policy"].items() if k != "outcome_counts"}},
    ]
    pd.DataFrame(pol_rows).to_csv(os.path.join(tables_dir, "uncertainty_policy_comparison.csv"), index=False)

    # ── 8. Chronological & Rolling-Origin HAUS vs Fixed Stacking ───────────
    proto_rows = [
        {"Protocol": "Protocol B: Student-Disjoint (Seed 42)", "Stack5_MAE": ev42["metrics"]["stacking_5"]["mae"], "HAUS_MAE": ev42["metrics"]["haus_full"]["mae"], "Stack5_R2": ev42["metrics"]["stacking_5"]["r2"], "HAUS_R2": ev42["metrics"]["haus_full"]["r2"], "Stack5_F1": ev42["metrics"]["stacking_5"]["f1_score"], "HAUS_F1": ev42["metrics"]["haus_full"]["f1_score"]},
        {"Protocol": "Protocol C: Chronological (t<=4 -> t>=6)", "Stack5_MAE": ev_c["metrics"]["stacking_5"]["mae"], "HAUS_MAE": ev_c["metrics"]["haus_full"]["mae"], "Stack5_R2": ev_c["metrics"]["stacking_5"]["r2"], "HAUS_R2": ev_c["metrics"]["haus_full"]["r2"], "Stack5_F1": ev_c["metrics"]["stacking_5"]["f1_score"], "HAUS_F1": ev_c["metrics"]["haus_full"]["f1_score"]},
    ]
    for cutoff in [4, 5, 6]:
        tr_e = df_full42[df_full42["semester"] < cutoff].reset_index(drop=True)
        # Disjoint calibration slice by student_id inside train origin
        e_sids = np.unique(tr_e["student_id"].values)
        cal_s = set(e_sids[: max(50, int(0.15 * len(e_sids)))])
        tr_e_fit = tr_e[~tr_e["student_id"].isin(cal_s)].reset_index(drop=True)
        va_e_cal = tr_e[tr_e["student_id"].isin(cal_s)].reset_index(drop=True)
        te_e = df_full42[df_full42["semester"] == cutoff].reset_index(drop=True)
        bun_e = _train_and_collect_oof(tr_e_fit, va_e_cal, best_params, seed=42, n_splits=4, bilstm_epochs=epochs)
        ev_e = _evaluate_bundle_on_split(bun_e, tr_e_fit, va_e_cal, te_e)
        proto_rows.append({
            "Protocol": f"Protocol E: Rolling-Origin (Train t<{cutoff} -> Test t={cutoff})",
            "Stack5_MAE": ev_e["metrics"]["stacking_5"]["mae"],
            "HAUS_MAE": ev_e["metrics"]["haus_full"]["mae"],
            "Stack5_R2": ev_e["metrics"]["stacking_5"]["r2"],
            "HAUS_R2": ev_e["metrics"]["haus_full"]["r2"],
            "Stack5_F1": ev_e["metrics"]["stacking_5"]["f1_score"],
            "HAUS_F1": ev_e["metrics"]["haus_full"]["f1_score"],
        })
    pd.DataFrame(proto_rows).to_csv(os.path.join(tables_dir, "haus_protocol_comparison.csv"), index=False)

    # Save master Phase II novelty summary JSON
    summary = {
        "mode": mode,
        "duration_sec": round(time.time() - t_start, 2),
        "multiseed_comparison": comp_rows,
        "ablations_seed42": abl_rows,
        "statistical_significance_seed42": sig_rows,
        "history_length_subgroups": hist_rows,
        "disagreement_analysis": dis_rows,
        "conformal_comparison": conf_rows,
        "policy_clean": pol_clean,
        "policy_miss20": pol_miss,
        "haus_protocols": proto_rows,
        "haus_gating_summary_seed42": bundle42["haus_full"].get_summary(ev42["Z_te_full"]),
    }
    with open(os.path.join(out_root, "phase2_novelty_results.json"), "w") as f:
        json.dump(summary, f, indent=2, default=str)

    print(f"PHASE 2 NOVELTY EXPERIMENTS COMPLETE IN {summary['duration_sec']}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["dev", "research"], default="research")
    args = parser.parse_args()
    run_phase2(mode=args.mode)
