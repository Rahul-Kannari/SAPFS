"""
SAPFS — Complete Research-Grade Validation & Experimental Suite
Executes all phases end-to-end with zero data leakage:
  1. Dataset Provenance & Auditing (Kaggle, Sample CSV, Legacy DGP, Realistic Benchmark, UCI)
  2. Optuna HPO on train/val ONLY (--mode dev or --mode research)
  3. Main 14-Model Protocol B Benchmark across 5 random seeds (42, 123, 2026, 2027, 3407)
  4. Protocols A, B, C, D, E Comparison
  5. Multi-Horizon Forecasting (Recursive vs Direct, h = 1, 2, 3)
  6. Conformal Prediction Intervals & Risk Probability Calibration
  7. 12-Configuration Ablation Study
  8. Student-Cluster Statistical Significance Analysis
  9. Robustness & Sensitivity Analysis
 10. Explainable AI Validation (TreeSHAP + Ridge Decomposition + Permutation + Stability)
 11. External Real-World Validation (UCI Math & Portuguese)
 12. 8-Agent Runtime Latency Benchmark (RQ6)
"""
import os
import sys
import json
import time
import argparse
import logging
import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, os.path.dirname(__file__))

from data_generator import (
    generate_legacy_dataset,
    generate_realistic_longitudinal_dataset,
)
from agents.feature_engineering_agent import FeatureEngineeringAgent, CANONICAL_FEATURES
from agents.optimization_agent import OptimizationAgent
from research.research_exporter import ResearchExporter
from evaluation.model_evaluator import compute_regression_metrics, compute_classification_metrics
from research_experiments_part1 import (
    split_student_disjoint,
    run_dataset_provenance,
    evaluate_14_models_on_split,
    run_validation_protocols,
    run_multi_horizon_experiment,
    run_uci_external_validation,
)
from research_experiments_part2 import (
    run_ablation_study,
    run_statistical_significance,
    run_robustness_analysis,
    run_shap_validation,
    run_agent_latency_benchmark,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

SEEDS = [42, 123, 2026, 2027, 3407]


def plot_training_curves(histories: dict, figures_dir: str):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    colors = {"lstm": "#f59e0b", "bilstm": "#2563eb", "bilstm_attention": "#059669"}
    for name, hist in histories.items():
        if not hist or "mae" not in hist:
            continue
        epochs = np.arange(1, len(hist["mae"]) + 1)
        c = colors.get(name, "#333333")
        axes[0].plot(epochs, hist["mae"], linestyle="--", color=c, alpha=0.65, label=f"{name} (train)")
        if "val_mae" in hist:
            axes[0].plot(epochs, hist["val_mae"], linestyle="-", color=c, linewidth=2, label=f"{name} (val)")
        if "loss" in hist:
            axes[1].plot(epochs, hist["loss"], linestyle="--", color=c, alpha=0.65, label=f"{name} (train)")
        if "val_loss" in hist:
            axes[1].plot(epochs, hist["val_loss"], linestyle="-", color=c, linewidth=2, label=f"{name} (val)")

    axes[0].set_title("Sequence Models — MAE Training Curves", fontweight="bold")
    axes[0].set_xlabel("Epoch")
    axes[0].set_ylabel("MAE (SGPA)")
    axes[0].legend(fontsize=7.5)
    axes[0].grid(alpha=0.3)

    axes[1].set_title("Sequence Models — Huber Loss Curves", fontweight="bold")
    axes[1].set_xlabel("Epoch")
    axes[1].set_ylabel("Huber Loss")
    axes[1].legend(fontsize=7.5)
    axes[1].grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(figures_dir, "training_curves.png"), dpi=200)
    plt.close(fig)


def plot_calibration_and_cm(cal_eval: dict, stack5_metrics: dict, figures_dir: str):
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3))

    # Reliability diagram
    axes[0].plot([0, 1], [0, 1], "k--", label="Perfect Calibration")
    for k, lbl, c in [
        ("uncalibrated", "Uncalibrated Score", "#ef4444"),
        ("platt_sigmoid", "Platt Sigmoid", "#2563eb"),
        ("isotonic", "Isotonic Calibration", "#059669"),
    ]:
        if k in cal_eval:
            axes[0].plot(
                cal_eval[k]["mean_predicted_value"],
                cal_eval[k]["fraction_of_positives"],
                marker="o",
                color=c,
                label=f"{lbl} (Brier={cal_eval[k]['brier_score']:.4f})",
            )
    axes[0].set_title("At-Risk Probability Calibration Curve", fontweight="bold")
    axes[0].set_xlabel("Mean Predicted Probability")
    axes[0].set_ylabel("Observed At-Risk Fraction")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    # Confusion Matrix
    cm = np.array(stack5_metrics["confusion_matrix"])
    im = axes[1].imshow(cm, cmap="Blues")
    axes[1].set_xticks([0, 1])
    axes[1].set_yticks([0, 1])
    axes[1].set_xticklabels(["Not At-Risk (>=6.0)", "At-Risk (<6.0)"])
    axes[1].set_yticklabels(["Not At-Risk (>=6.0)", "At-Risk (<6.0)"])
    axes[1].set_xlabel("Predicted Class")
    axes[1].set_ylabel("True Class")
    axes[1].set_title(
        f"5-Model Hybrid Stack Confusion Matrix\n(F1={stack5_metrics['f1_score']:.3f}, MCC={stack5_metrics['mcc']:.3f})",
        fontweight="bold",
    )
    for i in range(2):
        for j in range(2):
            axes[1].text(j, i, str(cm[i, j]), ha="center", va="center", color="white" if cm[i, j] > cm.max() / 2 else "black", fontsize=12, fontweight="bold")

    plt.tight_layout()
    plt.savefig(os.path.join(figures_dir, "calibration_and_confusion_matrix.png"), dpi=200)
    plt.close(fig)


def plot_protocol_comparison(protocol_rows: list, figures_dir: str):
    df_p = pd.DataFrame(protocol_rows)
    sub = df_p[df_p["Model"].isin(["xgboost", "bilstm_attention", "stacking_4", "stacking_5"])]
    piv = sub.pivot(index="Protocol", columns="Model", values="MAE")

    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    piv.plot(kind="bar", ax=ax, width=0.75)
    ax.set_ylabel("Test MAE (SGPA units)")
    ax.set_title("Validation Protocol Comparison (Protocols A–E)", fontweight="bold")
    ax.tick_params(axis="x", rotation=22, labelsize=8)
    ax.grid(axis="y", alpha=0.3)
    ax.legend(title="Model", fontsize=8)
    plt.tight_layout()
    plt.savefig(os.path.join(figures_dir, "protocol_comparison.png"), dpi=200)
    plt.close(fig)


def run_suite(mode: str = "research", resume_tail: bool = False):
    t_suite_start = time.time()
    ml_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(ml_dir, ".."))
    out_root = os.path.join(project_root, "research_outputs")
    tables_dir = os.path.join(out_root, "tables")
    figures_dir = os.path.join(out_root, "figures")
    models_dir = os.path.join(ml_dir, "models")
    os.makedirs(tables_dir, exist_ok=True)
    os.makedirs(figures_dir, exist_ok=True)
    os.makedirs(models_dir, exist_ok=True)

    is_dev = mode == "dev"
    hpo_trials = 6 if is_dev else 10
    bilstm_epochs = 12 if is_dev else 18
    seeds_to_run = [42, 123] if is_dev else SEEDS

    print("=" * 76)
    print(f"  SAPFS RESEARCH VALIDATION SUITE — MODE={mode.upper()}")
    print("=" * 76)

    # ── 1. Dataset Provenance & Statistics ───────────────────
    logger.info("[Phase 2] Running dataset provenance & statistics audit...")
    prov_summary = run_dataset_provenance(project_root, tables_dir)

    # ── 2. Load/Generate Primary Realistic Benchmark ─────────
    df_bench = generate_realistic_longitudinal_dataset(n_students=2000, seed=42)
    df_tr_main, df_va_main, df_te_main = split_student_disjoint(df_bench, seed=42)

    # Audit comparison on Legacy DGP (demonstrating over-determinism vs realistic DGP)
    df_leg = generate_legacy_dataset(n_students=2000, seed=42)
    leg_tr, leg_va, leg_te = split_student_disjoint(df_leg, seed=42)
    fe_leg = FeatureEngineeringAgent()
    r_leg_tr = fe_leg.run(leg_tr, fit=True)
    r_leg_te = fe_leg.transform(leg_te)
    import xgboost as xgb
    m_leg = xgb.XGBRegressor(n_estimators=200, max_depth=5, learning_rate=0.05, random_state=42, verbosity=0)
    m_leg.fit(r_leg_tr["features_df"][r_leg_tr["feature_names"]].values, leg_tr["next_sgpa"].values)
    leg_pred = m_leg.predict(r_leg_te["features_df"][r_leg_tr["feature_names"]].values)
    legacy_audit_metrics = compute_regression_metrics(leg_te["next_sgpa"].values, leg_pred)
    logger.info(f"[Audit] Legacy DGP even with leak-free split -> MAE={legacy_audit_metrics['mae']}, R2={legacy_audit_metrics['r2']}")

    # ── 3. Optuna HPO (Strictly on Train/Val of Seed 42) ─────
    logger.info(f"[Phase 11] Running Optuna HPO ({hpo_trials} trials, train/val only)...")
    fe_hpo = FeatureEngineeringAgent()
    tr_hpo_res = fe_hpo.run(df_tr_main, fit=True, generate_seqs=True, seq_len=4)
    va_hpo_res = fe_hpo.transform(df_va_main, generate_seqs=True, seq_len=4)
    opt_agent = OptimizationAgent(n_trials=hpo_trials, cv_folds=3, seed=42)
    best_params = opt_agent.optimize(
        X_train=tr_hpo_res["features_df"][tr_hpo_res["feature_names"]].values,
        y_train=df_tr_main["next_sgpa"].values,
        groups=df_tr_main["student_id"].values,
        X_seq_tr=tr_hpo_res["X_sequences"],
        X_seq_va=va_hpo_res["X_sequences"],
        y_seq_va=df_va_main["next_sgpa"].values,
        models=["xgboost", "lightgbm", "catboost", "random_forest", "ridge", "bilstm"],
        force=False,
    )
    with open(os.path.join(out_root, "optuna_hpo_results.json"), "w") as f:
        json.dump(opt_agent.hpo_report, f, indent=2)

    if resume_tail:
        from agents.ensemble_prediction_agent import EnsemblePredictionAgent
        logger.info("[Resume-Tail] Loading persisted v3 ensemble and pre-computed CSVs from Phases 2–14...")
        ens_loaded = EnsemblePredictionAgent(include_bilstm=True, seed=42)
        ens_loaded._load()
        with open(os.path.join(models_dir, "evaluation_results_v3.json"), "r") as f:
            eval_v3_bundle = json.load(f)
        agg_rows = pd.read_csv(os.path.join(tables_dir, "multiseed_model_comparison.csv")).to_dict(orient="records")
        protocol_rows = pd.read_csv(os.path.join(tables_dir, "validation_protocols.csv")).to_dict(orient="records")
        mh_rows = pd.read_csv(os.path.join(tables_dir, "multi_horizon_forecasting.csv")).to_dict(orient="records")
        ablation_rows = pd.read_csv(os.path.join(tables_dir, "ablation_study.csv")).to_dict(orient="records")
        sig_rows = pd.read_csv(os.path.join(tables_dir, "statistical_significance.csv")).to_dict(orient="records")
        rob_rows = pd.read_csv(os.path.join(tables_dir, "robustness_analysis.csv")).to_dict(orient="records")
        main_res = {
            "ens_agent": ens_loaded,
            "ens_summary": {
                "n_features": eval_v3_bundle["n_features"],
                "meta_4_coef": eval_v3_bundle["meta_4_coef"],
                "meta_4_intercept": eval_v3_bundle["meta_4_intercept"],
                "meta_5_coef": eval_v3_bundle["meta_5_coef"],
                "meta_5_intercept": eval_v3_bundle["meta_5_intercept"],
            },
            "conformal": eval_v3_bundle["conformal"],
            "calibration": eval_v3_bundle["calibration"],
            "mature_window_metrics": eval_v3_bundle["mature_window_metrics"],
        }
        return _run_tail_phases(
            df_bench=df_bench,
            df_tr_main=df_tr_main,
            df_va_main=df_va_main,
            df_te_main=df_te_main,
            main_res=main_res,
            agg_rows=agg_rows,
            protocol_rows=protocol_rows,
            mh_rows=mh_rows,
            ablation_rows=ablation_rows,
            sig_rows=sig_rows,
            rob_rows=rob_rows,
            prov_summary=prov_summary,
            legacy_audit_metrics=legacy_audit_metrics,
            seeds_to_run=seeds_to_run,
            mode=mode,
            t_suite_start=t_suite_start,
            project_root=project_root,
            out_root=out_root,
            tables_dir=tables_dir,
            figures_dir=figures_dir,
        )

    # ── 4. Multi-Seed 14-Model Protocol B Benchmark ──────────
    logger.info(f"[Phase 6-10] Evaluating 14 models across seeds={seeds_to_run}...")
    seed_results = {}
    main_res = None
    for s in seeds_to_run:
        logger.info(f"  -> Running Protocol B (seed={s})...")
        df_s = generate_realistic_longitudinal_dataset(n_students=2000, seed=s) if s != 42 else df_bench
        d_tr, d_va, d_te = split_student_disjoint(df_s, seed=s)
        res_s = evaluate_14_models_on_split(
            d_tr, d_va, d_te, best_params=best_params, seed=s,
            bilstm_epochs=(bilstm_epochs if s == 42 else 12),
            n_oof_splits=(5 if s == 42 else 3),
            save_main_artifacts=(s == 42),
        )
        seed_results[s] = res_s["metrics"]
        if s == 42:
            main_res = res_s

    # Save Seed-42 main comparison table
    main_rows = []
    for m_name, m_dict in main_res["metrics"].items():
        row = {"Model": m_name}
        for k, v in m_dict.items():
            if k not in ("confusion_matrix", "pr_curve", "feature_importance"):
                row[k] = v
        main_rows.append(row)
    pd.DataFrame(main_rows).to_csv(os.path.join(tables_dir, "main_model_comparison_seed42.csv"), index=False)

    # Aggregate Multi-Seed Mean ± Std & 95% t-CI
    agg_rows = []
    model_names = list(main_res["metrics"].keys())
    metric_keys = ["mae", "rmse", "r2", "medae", "tolerance_acc_025", "tolerance_acc_050", "tolerance_acc_100", "cls_accuracy", "balanced_accuracy", "precision", "recall", "specificity", "f1_score", "macro_f1", "mcc", "roc_auc", "pr_auc", "brier_score"]
    for m in model_names:
        agg_r = {"Model": m, "N_Seeds": len(seeds_to_run)}
        for mk in metric_keys:
            vals = [seed_results[s][m][mk] for s in seeds_to_run]
            mean_v = float(np.mean(vals))
            std_v = float(np.std(vals, ddof=1)) if len(vals) > 1 else 0.0
            ci_half = float(stats.t.ppf(0.975, df=len(vals) - 1) * std_v / np.sqrt(len(vals))) if len(vals) > 1 else 0.0
            agg_r[f"{mk}_mean"] = round(mean_v, 4)
            agg_r[f"{mk}_std"] = round(std_v, 4)
            agg_r[f"{mk}_ci95"] = round(ci_half, 4)
        agg_rows.append(agg_r)
    pd.DataFrame(agg_rows).to_csv(os.path.join(tables_dir, "multiseed_model_comparison.csv"), index=False)

    # Save evaluation_results_v3.json & ensemble_metrics_v2.json for Backend/Frontend API
    eval_v3_bundle = {
        "protocol": "Protocol B: Student-Level Disjoint Holdout (70/15/15, seed=42) + 5-seed summary",
        "n_features": len(CANONICAL_FEATURES),
        "feature_names": CANONICAL_FEATURES,
        "meta_4_coef": main_res["ens_summary"]["meta_4_coef"],
        "meta_4_intercept": main_res["ens_summary"]["meta_4_intercept"],
        "meta_5_coef": main_res["ens_summary"]["meta_5_coef"],
        "meta_5_intercept": main_res["ens_summary"]["meta_5_intercept"],
        "conformal": main_res["conformal"],
        "calibration": main_res["calibration"],
        "mature_window_metrics": main_res["mature_window_metrics"],
        "models": main_res["metrics"],
    }
    with open(os.path.join(models_dir, "evaluation_results_v3.json"), "w") as f:
        json.dump(eval_v3_bundle, f, indent=2)
    with open(os.path.join(models_dir, "ensemble_metrics_v2.json"), "w") as f:
        json.dump(
            {k: {"mae": v["mae"], "rmse": v["rmse"], "r2": v["r2"], "accuracy": v["tolerance_acc_050"]}
             for k, v in main_res["metrics"].items()},
            f,
            indent=2,
        )
    ResearchExporter(main_res["metrics"]).export_all()

    plot_training_curves(main_res["training_histories"], figures_dir)
    plot_calibration_and_cm(main_res["calibration"], main_res["metrics"]["stacking_5"], figures_dir)

    # ── 5. Protocols A, B, C, D, E Comparison ────────────────
    logger.info("[Phase 9] Running Validation Protocols A–E...")
    protocol_rows = run_validation_protocols(df_bench, best_params=best_params, seed=42)
    pd.DataFrame(protocol_rows).to_csv(os.path.join(tables_dir, "validation_protocols.csv"), index=False)
    plot_protocol_comparison(protocol_rows, figures_dir)

    # ── 6. Multi-Horizon Forecasting (Recursive vs Direct) ───
    logger.info("[Phase 8] Running Multi-Horizon Forecasting (Recursive vs Direct)...")
    mh_rows = run_multi_horizon_experiment(df_bench, best_params=best_params, seed=42)
    pd.DataFrame(mh_rows).to_csv(os.path.join(tables_dir, "multi_horizon_forecasting.csv"), index=False)

    # ── 7. 12-Configuration Ablation Study ───────────────────
    logger.info("[Phase 12] Running 12-Configuration Ablation Study...")
    ablation_rows = run_ablation_study(df_tr_main, df_va_main, df_te_main, main_res, best_params, figures_dir, seed=42)
    pd.DataFrame(ablation_rows).to_csv(os.path.join(tables_dir, "ablation_study.csv"), index=False)

    # ── 8. Statistical Significance Analysis ─────────────────
    logger.info("[Phase 13] Running Student-Cluster Statistical Significance...")
    sig_rows = run_statistical_significance(
        main_res["y_test"], main_res["predictions"], main_res["test_student_ids"], seed=42
    )
    pd.DataFrame(sig_rows).to_csv(os.path.join(tables_dir, "statistical_significance.csv"), index=False)

    # ── 9. Robustness & Sensitivity Analysis ─────────────────
    logger.info("[Phase 14] Running Robustness & Sensitivity Analysis...")
    rob_rows = run_robustness_analysis(
        df_tr_main, df_va_main, df_te_main, main_res["ens_agent"], best_params, figures_dir, seed=42
    )
    pd.DataFrame(rob_rows).to_csv(os.path.join(tables_dir, "robustness_analysis.csv"), index=False)

    return _run_tail_phases(
        df_bench=df_bench,
        df_tr_main=df_tr_main,
        df_va_main=df_va_main,
        df_te_main=df_te_main,
        main_res=main_res,
        agg_rows=agg_rows,
        protocol_rows=protocol_rows,
        mh_rows=mh_rows,
        ablation_rows=ablation_rows,
        sig_rows=sig_rows,
        rob_rows=rob_rows,
        prov_summary=prov_summary,
        legacy_audit_metrics=legacy_audit_metrics,
        seeds_to_run=seeds_to_run,
        mode=mode,
        t_suite_start=t_suite_start,
        project_root=project_root,
        out_root=out_root,
        tables_dir=tables_dir,
        figures_dir=figures_dir,
    )


def _run_tail_phases(
    df_bench,
    df_tr_main,
    df_va_main,
    df_te_main,
    main_res,
    agg_rows,
    protocol_rows,
    mh_rows,
    ablation_rows,
    sig_rows,
    rob_rows,
    prov_summary,
    legacy_audit_metrics,
    seeds_to_run,
    mode,
    t_suite_start,
    project_root,
    out_root,
    tables_dir,
    figures_dir,
):
    # ── 10. Explainable AI Validation (SHAP) ─────────────────
    logger.info("[Phase 15] Running Explainable AI Validation & Plots...")
    shap_summary = run_shap_validation(df_tr_main, df_te_main, main_res["ens_agent"], figures_dir, tables_dir, seed=42)

    # ── 11. External Real-World Validation (UCI) ─────────────
    logger.info("[Phase 5.3] Running External UCI Student Performance Validation...")
    uci_rows = run_uci_external_validation(project_root, seed=42)
    pd.DataFrame(uci_rows).to_csv(os.path.join(tables_dir, "uci_external_validation.csv"), index=False)

    # ── 12. 8-Agent Latency Benchmark (RQ6) ──────────────────
    # Ensure v3 RiskWarningAgent artifacts (31 canonical features) exist before orchestrator load
    models_dir = os.path.join(project_root, "ml_service", "models")
    if not os.path.exists(os.path.join(models_dir, "iso_forest_v3.pkl")):
        from agents.risk_warning_agent import RiskWarningAgent
        tr_fe = main_res["ens_agent"].fe_agent.transform(df_tr_main, generate_seqs=False)
        X_tr_risk = tr_fe["features_df"][main_res["ens_agent"].feature_names].values
        y_risk_p = np.array([RiskWarningAgent.compute_risk_probability(r) for r in df_tr_main.to_dict(orient="records")], dtype=float)
        RiskWarningAgent().train(X_tr_risk, y_risk_p, feature_names=main_res["ens_agent"].feature_names)

    logger.info("[RQ6] Running Multi-Agent Latency Benchmark...")
    lat_rows = run_agent_latency_benchmark(df_te_main, n_samples=25)
    pd.DataFrame(lat_rows).to_csv(os.path.join(tables_dir, "agent_latency_benchmark.csv"), index=False)

    # Save complete master JSON summary
    master = {
        "mode": mode,
        "total_duration_sec": round(time.time() - t_suite_start, 2),
        "seeds_evaluated": seeds_to_run,
        "provenance": prov_summary,
        "legacy_dgp_leakfree_audit": legacy_audit_metrics,
        "main_seed42_summary": main_res["ens_summary"],
        "conformal": main_res["conformal"],
        "calibration": main_res["calibration"],
        "mature_window_metrics": main_res["mature_window_metrics"],
        "multiseed_comparison": agg_rows,
        "validation_protocols": protocol_rows,
        "multi_horizon": mh_rows,
        "ablation": ablation_rows,
        "statistical_significance": sig_rows,
        "robustness": rob_rows,
        "shap_validation": shap_summary,
        "uci_external": uci_rows,
        "agent_latency": lat_rows,
    }
    with open(os.path.join(out_root, "experiment_results.json"), "w") as f:
        json.dump(master, f, indent=2, default=str)

    print("\n" + "=" * 76)
    print(f"  RESEARCH VALIDATION SUITE COMPLETED IN {master['total_duration_sec']}s")
    print(f"  Outputs saved to: {out_root}")
    print("=" * 76)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["dev", "research"], default="research")
    parser.add_argument("--resume-tail", action="store_true")
    args = parser.parse_args()
    run_suite(mode=args.mode, resume_tail=args.resume_tail)
