"""
SAPFS Phase II (Phase 12) — Publication-Quality 25-Figure Generator
Generates all 25 required figures (fig01..fig25) plus convenience aliases in BOTH
300 DPI PNG and vector PDF formats inside research_outputs/figures/.
Every numeric figure reads strictly from verified CSV/JSON experimental artifacts.
"""
import os
import sys
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9.5,
    "axes.titlesize": 11,
    "axes.titleweight": "bold",
    "axes.labelsize": 9.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "legend.fontsize": 8.5,
    "figure.titlesize": 12.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "savefig.bbox": "tight",
    "savefig.dpi": 300,
})

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FIG_DIR = os.path.join(ROOT, "research_outputs", "figures")
TAB_DIR = os.path.join(ROOT, "research_outputs", "tables")
LOG_DIR = os.path.join(ROOT, "research_outputs", "logs")
PRED_DIR = os.path.join(ROOT, "research_outputs", "predictions")
os.makedirs(FIG_DIR, exist_ok=True)


def save_fig(fig, stem: str, alias_png: str = None):
    png_path = os.path.join(FIG_DIR, f"{stem}.png")
    pdf_path = os.path.join(FIG_DIR, f"{stem}.pdf")
    fig.savefig(png_path, dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(pdf_path, bbox_inches="tight", facecolor="white")
    if alias_png:
        fig.savefig(os.path.join(FIG_DIR, alias_png), dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def draw_box(ax, x, y, w, h, title, body="", fc="#f8fafc", ec="#334155", title_color="#0f172a", lw=1.3):
    box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.015,rounding_size=0.02", fc=fc, ec=ec, lw=lw)
    ax.add_patch(box)
    if body:
        ax.text(x + w / 2, y + h * 0.68, title, ha="center", va="center", fontsize=8.8, fontweight="bold", color=title_color)
        ax.text(x + w / 2, y + h * 0.30, body, ha="center", va="center", fontsize=7.6, color="#334155", linespacing=1.25)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=8.8, fontweight="bold", color=title_color, linespacing=1.25)


def draw_arrow(ax, x1, y1, x2, y2, color="#475569", lw=1.4, label=None, lx=None, ly=None):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, mutation_scale=12))
    if label:
        ax.text(lx if lx is not None else (x1 + x2) / 2, ly if ly is not None else (y1 + y2) / 2,
                label, ha="center", va="center", fontsize=7.5, color=color,
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))


# ── SECTION A: 7 ARCHITECTURAL & METHODOLOGICAL DIAGRAMS ─────────────────────

def fig01_system_architecture():
    fig, ax = plt.subplots(figsize=(11.5, 6.2))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.set_title("Fig. 1. End-to-End SAPFS 8-Agent Full-Stack & Inference Architecture", pad=12)

    draw_box(ax, 0.03, 0.72, 0.22, 0.20, "1. Client Presentation Layer", "React 18 + Tailwind + Recharts\nAdmin / Faculty / Student RBAC\nEvaluation & Risk Dashboards", fc="#eff6ff", ec="#2563eb", title_color="#1e3a8a")
    draw_box(ax, 0.32, 0.72, 0.28, 0.20, "2. FastAPI + JWT Gateway", "REST API v1/v2 (/agents/*)\nSQLAlchemy ORM + Pydantic\nPostgreSQL 16 + Audit Logs", fc="#f0fdf4", ec="#16a34a", title_color="#14532d")
    draw_box(ax, 0.67, 0.72, 0.30, 0.20, "3. Orchestrator & Cache", "AgentCoordinator (8 Agents)\nPersisted v3 Artifacts & Scalers\nStrict Student-ID Disjoint Serving", fc="#fefce8", ec="#ca8a04", title_color="#713f12")

    draw_arrow(ax, 0.25, 0.82, 0.32, 0.82, label="JWT")
    draw_arrow(ax, 0.60, 0.82, 0.67, 0.82, label="Payload")

    # Agent Pipeline Middle Band
    draw_box(ax, 0.03, 0.36, 0.17, 0.24, "Agent 1: Feature\nEngineering", "31 Temporal Cutoff\nFeatures + Seq (4x31)", fc="#f5f3ff", ec="#7c3aed", title_color="#4c1d95")
    draw_box(ax, 0.22, 0.36, 0.19, 0.24, "Agent 2: Ensemble &\nHAUS Gating", "XGB + LGBM + CB + RF\n+ BiLSTM-Attention", fc="#fff1f2", ec="#e11d48", title_color="#881337")
    draw_box(ax, 0.43, 0.36, 0.17, 0.24, "Agent 3: Optuna\n& Forecasting", "BiLSTM Multi-Step\nTrajectory Forecaster", fc="#ecfeff", ec="#0891b2", title_color="#164e63")
    draw_box(ax, 0.62, 0.36, 0.17, 0.24, "Agent 4-5: Risk &\nUncertainty Policy", "Isotonic + Normalized\nConformal Triage", fc="#fff7ed", ec="#ea580c", title_color="#7c2d12")
    draw_box(ax, 0.81, 0.36, 0.16, 0.24, "Agent 6-8: XAI &\nAdvisory LLM", "TreeSHAP + IG\nRecommendations", fc="#f0fdfa", ec="#0d9488", title_color="#134e4a")

    draw_arrow(ax, 0.82, 0.72, 0.115, 0.60)
    for x in [0.20, 0.41, 0.60, 0.79]:
        draw_arrow(ax, x, 0.48, x + 0.02, 0.48)

    draw_box(ax, 0.08, 0.06, 0.84, 0.19, "4. Verified Research & External Validation Outputs",
             "Predictions + 90%/95% Conformal Bounds + Triage Tier + Joint Attribution | Reproducibility Manifest + SHA-256 + Independent Audit",
             fc="#f1f5f9", ec="#475569", title_color="#0f172a")
    draw_arrow(ax, 0.89, 0.36, 0.75, 0.25)
    save_fig(fig, "fig01_system_architecture")


def fig02_leakage_free_pipeline():
    fig, ax = plt.subplots(figsize=(11.5, 5.2))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.set_title("Fig. 2. Strictly Causal Cutoff & Student-Disjoint Validation Pipeline (Zero Leakage)", pad=12)

    draw_box(ax, 0.03, 0.56, 0.20, 0.28, "Causal Cutoff Filter (t)", "Inputs <= Semester t / Day D\nZero Future SGPA/Unreg\nHistorical Mask Padding", fc="#eff6ff", ec="#2563eb", title_color="#1e3a8a")
    draw_box(ax, 0.28, 0.56, 0.21, 0.28, "Student-Disjoint Split", "GroupShuffleSplit(student_id)\n70% Train | 15% Cal | 15% Test\nZero Student ID Overlap", fc="#f0fdf4", ec="#16a34a", title_color="#14532d")
    draw_box(ax, 0.54, 0.56, 0.20, 0.28, "Fold-Isolated FE", "Median Imputer & Scaler\nFit ONLY on Train / Fold-Train\nApply .transform() to Val/Test", fc="#fefce8", ec="#ca8a04", title_color="#713f12")
    draw_box(ax, 0.79, 0.56, 0.18, 0.28, "Locked Evaluation", "No SMOTE on Val/Test\nPaired Wilcoxon + Holm\nSeed Stability + OULAD", fc="#fff1f2", ec="#e11d48", title_color="#881337")

    draw_arrow(ax, 0.23, 0.70, 0.28, 0.70)
    draw_arrow(ax, 0.49, 0.70, 0.54, 0.70)
    draw_arrow(ax, 0.74, 0.70, 0.79, 0.70)

    draw_box(ax, 0.12, 0.12, 0.76, 0.27, "Legacy Leakage Pitfalls Eliminated vs SAPFS v3 / Phase II",
             "1. Row-level KFold -> Replaced by GroupKFold(student_id) | 2. Global Scaler -> Fit strictly per fold\n"
             "3. Synthetic Future Features -> Removed from predictors | 4. OULAD Multi-Enrollment -> Filtered by unique id_student",
             fc="#f8fafc", ec="#64748b", title_color="#0f172a")
    draw_arrow(ax, 0.64, 0.56, 0.50, 0.39)
    save_fig(fig, "fig02_leakage_free_pipeline")


def fig03_hybrid_adaptive_stacking():
    fig, ax = plt.subplots(figsize=(11.8, 6.0))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.set_title("Fig. 3. HAUS-SAPFS: History-Adaptive & Uncertainty-Aware Hybrid Stacking Architecture", pad=12)

    draw_box(ax, 0.02, 0.44, 0.14, 0.28, "Cutoff Input x_t", "31 Non-Anticipatory\nFeatures + Seq (4x31)\n+ Metadata (L_t, c_t)", fc="#f1f5f9", ec="#334155")
    draw_box(ax, 0.21, 0.62, 0.21, 0.28, "Tabular Tree Base Branch", "XGBoost | LightGBM\nCatBoost | Random Forest\nPredictions [f_1..f_4]", fc="#ecfeff", ec="#0891b2", title_color="#164e63")
    draw_box(ax, 0.21, 0.22, 0.21, 0.28, "Temporal Sequence Branch", "Masking(0.0) + 2x BiLSTM\n+ Additive Attention\nPrediction [f_5]", fc="#f5f3ff", ec="#7c3aed", title_color="#4c1d95")
    draw_box(ax, 0.48, 0.16, 0.21, 0.28, "Meta-Feature Extractor z(x)", "History Length L_t, Cold-Start\nCompleteness, Volatility\nDisagreement D(x), Gap", fc="#fefce8", ec="#ca8a04", title_color="#713f12")
    draw_box(ax, 0.48, 0.58, 0.21, 0.30, "L2 Softmax Gating Network", "w_m(x) = softmax(a_m+z^T theta)\nSimplex: w_m >= 0, sum = 1\nTrained strictly on OOF", fc="#fff1f2", ec="#e11d48", title_color="#881337")
    draw_box(ax, 0.75, 0.38, 0.23, 0.36, "HAUS Output & Uncertainty", "y_hat = sum w_m(x) f_m(x)\nNormalized Conformal [L, U]\nIsotonic Risk p_risk(x)\n4-Tier Triage Action", fc="#f0fdf4", ec="#16a34a", title_color="#14532d")

    draw_arrow(ax, 0.16, 0.64, 0.21, 0.75)
    draw_arrow(ax, 0.16, 0.50, 0.21, 0.36)
    draw_arrow(ax, 0.16, 0.45, 0.48, 0.30)
    draw_arrow(ax, 0.42, 0.76, 0.48, 0.76)
    draw_arrow(ax, 0.42, 0.34, 0.48, 0.34)
    draw_arrow(ax, 0.585, 0.44, 0.585, 0.58)
    draw_arrow(ax, 0.69, 0.73, 0.75, 0.61)
    draw_arrow(ax, 0.69, 0.30, 0.75, 0.46)
    save_fig(fig, "fig03_hybrid_adaptive_stacking")


def fig04_bilstm_attention():
    fig, ax = plt.subplots(figsize=(11.0, 4.6))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.set_title("Fig. 4. Masked Bidirectional LSTM with Additive Attention Mechanism", pad=12)

    draw_box(ax, 0.03, 0.35, 0.16, 0.35, "Rolling Sequence\n(B, T=4, F=31)", "Zero-padded on short\nhistory (L < 4)\nOULAD: (B, W+2, 6)", fc="#eff6ff", ec="#2563eb")
    draw_box(ax, 0.23, 0.35, 0.14, 0.35, "Masking Layer\nmask_value=0.0", "Blocks padded zeros\nfrom LSTM state &\nattention weights", fc="#f8fafc", ec="#475569")
    draw_box(ax, 0.41, 0.35, 0.18, 0.35, "Encoder & Query\n2x BiLSTM Layers", "H_enc (B,T,2U) ->\nQuery H_q (B,1,2U)\nDropout + LayerNorm", fc="#f5f3ff", ec="#7c3aed", title_color="#4c1d95")
    draw_box(ax, 0.63, 0.35, 0.16, 0.35, "Additive Scale\nAttention Pooling", "alpha_t = softmax(q^T k_t)\nContext c = sum alpha_t h_t\nTemporal Saliency", fc="#fff1f2", ec="#e11d48", title_color="#881337")
    draw_box(ax, 0.83, 0.35, 0.14, 0.35, "Dense Head\nSGPA / Risk", "Dense(48, relu) ->\nDrop -> Linear [0,10]\n(or Sigmoid OULAD)", fc="#f0fdf4", ec="#16a34a", title_color="#14532d")

    for x in [0.19, 0.37, 0.59, 0.79]:
        draw_arrow(ax, x, 0.525, x + 0.04, 0.525)
    save_fig(fig, "fig04_bilstm_attention")


def fig05_uncertainty_triage_workflow():
    fig, ax = plt.subplots(figsize=(11.5, 5.4))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.set_title("Fig. 5. Uncertainty-Aware Early Academic Risk Triage & Conformal Decision Policy", pad=12)

    draw_box(ax, 0.03, 0.36, 0.22, 0.34, "HAUS Forecast Tuple", "Point Prediction y_hat(x)\nNormalized Bound [L_90, U_90]\nIsotonic Risk p_risk(x)\nDisagreement D(x), Comp c_t", fc="#eff6ff", ec="#2563eb")
    draw_box(ax, 0.34, 0.68, 0.25, 0.22, "Tier 1: High-Confidence At-Risk", "U_90 < 6.0 OR p_risk >= 0.75\n(Low uncertainty, high severity)", fc="#fef2f2", ec="#dc2626", title_color="#991b1b")
    draw_box(ax, 0.34, 0.41, 0.25, 0.22, "Tier 2: Uncertain / Disagreement", "6.0 in [L_90, U_90] AND\n(D(x) > q_75 or |w|>2.4 or 0.3<p<0.75)", fc="#fff7ed", ec="#ea580c", title_color="#9a3412")
    draw_box(ax, 0.34, 0.14, 0.25, 0.22, "Tier 3 / 4: Preventive vs Safe", "Incomplete (c_t < 0.85) -> Check-in\nL_90 >= 6.0 & p_risk < 0.25 -> Safe", fc="#f0fdf4", ec="#16a34a", title_color="#14532d")

    draw_box(ax, 0.67, 0.68, 0.29, 0.22, "Action 1: Immediate Escalation", "Mandatory Advisor Intervention &\nRemedial Study Plan within 72h", fc="#fee2e2", ec="#b91c1c")
    draw_box(ax, 0.67, 0.41, 0.29, 0.22, "Action 2: Faculty Triage Review", "Flagged as Ambiguous / Boundary\nRequest Mid-Term Grade Check", fc="#ffedd5", ec="#c2410c")
    draw_box(ax, 0.67, 0.14, 0.29, 0.22, "Action 3/4: Low-Touch Tracking", "Automated LMS Monitoring or\nMissing-Record Completion Prompt", fc="#dcfce7", ec="#15803d")

    for ty in [0.79, 0.52, 0.25]:
        draw_arrow(ax, 0.25, 0.53, 0.34, ty)
        draw_arrow(ax, 0.59, ty, 0.67, ty)
    save_fig(fig, "fig05_uncertainty_triage_workflow")


def fig06_hybrid_explainability_pipeline():
    fig, ax = plt.subplots(figsize=(11.0, 4.8))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.set_title("Fig. 6. Hybrid Temporal & End-to-End HAUS Gating Explainability Pipeline", pad=12)

    draw_box(ax, 0.03, 0.55, 0.24, 0.28, "Tabular Base Attribution\n(TreeSHAP)", "Exact path TreeSHAP per\nXGB / LGBM / CatBoost / RF\nWeighted by w_tree(x)", fc="#ecfeff", ec="#0891b2")
    draw_box(ax, 0.03, 0.16, 0.24, 0.28, "Temporal BiLSTM Attribution\n(Integrated Gradients)", "50-Step GradientTape IG(t, f)\nMask-aware Mean vs Zero Base\nCompleteness Axiom Verified", fc="#f5f3ff", ec="#7c3aed")
    draw_box(ax, 0.35, 0.35, 0.28, 0.32, "Linear Hybrid Combination\nvs Joint HAUS Perturbation", "phi_lin = sum w_m SHAP_m + w_b IG\nphi_joint = f_HAUS(x) - f_HAUS(x\\j)\nCaptures nonlinear gate shifts dw_m/dx", fc="#fff1f2", ec="#e11d48")
    draw_box(ax, 0.71, 0.35, 0.26, 0.32, "Verified Explanation Output", "Global Feature Importance Rank\n(t-3..t) Semester Heatmap\nIndividual Student Waterfall\nActionable Remediation Drivers", fc="#f0fdf4", ec="#16a34a")

    draw_arrow(ax, 0.27, 0.69, 0.35, 0.54)
    draw_arrow(ax, 0.27, 0.30, 0.35, 0.47)
    draw_arrow(ax, 0.63, 0.51, 0.71, 0.51)
    save_fig(fig, "fig06_hybrid_explainability_pipeline")


def fig07_validation_protocols_overview():
    fig, ax = plt.subplots(figsize=(11.5, 4.8))
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    ax.set_title("Fig. 7. Five-Protocol Leakage-Aware & External Longitudinal Evaluation Design", pad=12)

    protos = [
        ("Protocol A\nRow Random Split", "Diagnostic Baseline Only\nPermits same student across splits\nExposes optimism bias", "#f1f5f9", "#64748b"),
        ("Protocol B\n5-Seed Student-Disjoint", "GroupShuffleSplit(student_id)\n5 seeds x (70/15/15) + paired Wilcoxon\nPrimary internal benchmark", "#eff6ff", "#2563eb"),
        ("Protocol C & E\nChronological & Rolling", "Past t<=4 -> Future t>=6\n& Rolling Origin t=4,5,6\nTests temporal drift", "#fefce8", "#ca8a04"),
        ("Protocol D1\nUCI Student Math (N=395)", "External G3 Final Grade Transfer\nTabular Ridge Stacking\nCross-domain tabular baseline", "#ecfeff", "#0891b2"),
        ("Protocol D2\nOULAD Longitudinal (32.6k)", "Weeks 4, 8, 12 Causal Cutoffs\n28,785 Unique Students + 2013->2014\nReal-world early warning proof", "#f0fdf4", "#16a34a"),
    ]
    for i, (t, b, fc, ec) in enumerate(protos):
        draw_box(ax, 0.02 + i * 0.194, 0.22, 0.18, 0.58, t, b, fc=fc, ec=ec)
    save_fig(fig, "fig07_validation_protocols_overview")


# ── SECTION B: 18 DATA-DRIVEN EXPERIMENTAL FIGURES ───────────────────────────

def fig08_leakage_diagnostic():
    p = os.path.join(TAB_DIR, "validation_protocols.csv")
    df = pd.read_csv(p)
    # Show Stacking across protocols
    sub = df[df["Model"].astype(str).str.contains("Stacking|stacking|Ensemble", case=False, na=False)].copy()
    if len(sub) < 2:
        sub = df.groupby("Protocol").first().reset_index()
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.4))
    protos = sub["Protocol"].astype(str).tolist()
    short = [x.split("(")[0].strip()[:26] for x in protos]
    x = np.arange(len(short))
    axes[0].bar(x, sub["MAE"].values, color=["#94a3b8", "#2563eb", "#0891b2", "#ea580c", "#16a34a"][:len(x)])
    axes[0].set_xticks(x); axes[0].set_xticklabels(short, rotation=18, ha="right")
    axes[0].set_ylabel("MAE (Lower = Better)"); axes[0].set_title("Protocol Validation Error (MAE)")
    for xi, v in enumerate(sub["MAE"].values):
        axes[0].text(xi, v + 0.012, f"{v:.4f}", ha="center", fontsize=8)

    axes[1].bar(x, sub["R2"].values, color=["#94a3b8", "#2563eb", "#0891b2", "#ea580c", "#16a34a"][:len(x)])
    axes[1].set_xticks(x); axes[1].set_xticklabels(short, rotation=18, ha="right")
    axes[1].set_ylabel("R² Score (Higher = Better)"); axes[1].set_title("Protocol Explained Variance (R²)")
    for xi, v in enumerate(sub["R2"].values):
        axes[1].text(xi, v + 0.015, f"{v:.4f}", ha="center", fontsize=8)
    fig.suptitle("Fig. 8. Leakage-Free Validation Protocol Comparison (Protocols A–E)")
    fig.tight_layout()
    save_fig(fig, "fig08_leakage_diagnostic")


def fig09_and_fig10_adaptive_comparison():
    df = pd.read_csv(os.path.join(TAB_DIR, "adaptive_model_comparison.csv"))
    # Fig 09: All 8 configurations with 95% CI
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6))
    labels = [c.split(".", 1)[-1].strip() for c in df["Configuration"]]
    y_pos = np.arange(len(labels))
    cols = ["#94a3b8", "#64748b", "#0891b2", "#0284c7", "#2563eb", "#7c3aed", "#e11d48", "#be123c"][:len(labels)]

    axes[0].barh(y_pos, df["mae_mean"], xerr=df["mae_ci95"], color=cols, capsize=3)
    axes[0].set_yticks(y_pos); axes[0].set_yticklabels(labels)
    axes[0].invert_yaxis()
    axes[0].set_xlabel("MAE ± 95% CI (SGPA, Lower = Better)")
    axes[0].set_title("5-Seed Next-SGPA Prediction Error")
    for yi, m in enumerate(df["mae_mean"]):
        axes[0].text(m + 0.008, yi, f"{m:.4f}", va="center", fontsize=8)

    axes[1].barh(y_pos, df["f1_score_mean"], xerr=df["f1_score_ci95"], color=cols, capsize=3)
    axes[1].set_yticks(y_pos); axes[1].set_yticklabels([""] * len(labels))
    axes[1].invert_yaxis()
    axes[1].set_xlabel("At-Risk F1-Score ± 95% CI (Higher = Better)")
    axes[1].set_title("5-Seed Early At-Risk Classification (SGPA < 6.0)")
    for yi, f1v in enumerate(df["f1_score_mean"]):
        axes[1].text(f1v + 0.005, yi, f"{f1v:.4f}", va="center", fontsize=8)
    fig.suptitle("Fig. 9. Five-Seed Student-Disjoint Comparison Across All 8 Model Configurations")
    fig.tight_layout()
    save_fig(fig, "fig09_multiseed_model_comparison")

    # Fig 10: Focused comparison (Fixed vs HAUS vs Baselines across MAE, RMSE, F1, AUC)
    fig2, ax2 = plt.subplots(figsize=(10.5, 4.4))
    sub = df.iloc[:7].copy()
    x = np.arange(len(sub))
    w = 0.20
    ax2.bar(x - 1.5*w, sub["mae_mean"], width=w, label="MAE", color="#2563eb")
    ax2.bar(x - 0.5*w, sub["rmse_mean"], width=w, label="RMSE", color="#0891b2")
    ax2.bar(x + 0.5*w, sub["f1_score_mean"], width=w, label="At-Risk F1", color="#16a34a")
    ax2.bar(x + 1.5*w, sub["roc_auc_mean"], width=w, label="ROC-AUC", color="#e11d48")
    ax2.set_xticks(x)
    ax2.set_xticklabels([c.split(".", 1)[-1].strip() for c in sub["Configuration"]], rotation=18, ha="right")
    ax2.set_ylim(0, 1.05)
    ax2.set_ylabel("Metric Value")
    ax2.set_title("Fig. 10. Multi-Metric Comparison: Baselines, Fixed Ridge Stacking & HAUS-SAPFS")
    ax2.legend(ncol=4, loc="upper center")
    fig2.tight_layout()
    save_fig(fig2, "fig10_adaptive_model_comparison", alias_png="adaptive_model_comparison.png")


def fig11_and_fig12_history_and_weights():
    df_h = pd.read_csv(os.path.join(TAB_DIR, "history_length_analysis.csv"))
    df_p = pd.read_csv(os.path.join(PRED_DIR, "test_predictions.csv"))

    # Fig 11: Adaptive Gating Weights w_m(x) across History Length
    df_p["Sem_Bin"] = np.where(df_p["semester"] >= 4, "4+ Semesters", df_p["semester"].astype(str) + " Sem")
    order_bins = ["1 Sem", "2 Sem", "3 Sem", "4+ Semesters"]
    wcols = ["w_xgboost", "w_lightgbm", "w_catboost", "w_random_forest", "w_bilstm_attention"]
    wnames = ["XGBoost", "LightGBM", "CatBoost", "Random Forest", "BiLSTM-Attention"]
    grp = df_p.groupby("Sem_Bin")[wcols].mean().reindex([b for b in order_bins if b in df_p["Sem_Bin"].values])

    fig1, ax1 = plt.subplots(figsize=(9.5, 4.6))
    bottom = np.zeros(len(grp))
    palette = ["#2563eb", "#0891b2", "#16a34a", "#f59e0b", "#7c3aed"]
    x = np.arange(len(grp))
    for i, (wc, wn) in enumerate(zip(wcols, wnames)):
        vals = grp[wc].values
        ax1.bar(x, vals, bottom=bottom, label=wn, color=palette[i], width=0.58)
        for xi, v in enumerate(vals):
            if v > 0.08:
                ax1.text(xi, bottom[xi] + v / 2, f"{v:.3f}", ha="center", va="center", color="white", fontsize=8, fontweight="bold")
        bottom += vals
    ax1.set_xticks(x); ax1.set_xticklabels(grp.index.tolist())
    ax1.set_ylim(0, 1.05); ax1.set_ylabel("Mean HAUS Gating Weight w_m(x)")
    ax1.set_title("Fig. 11. Mean HAUS-SAPFS Adaptive Gating Weights Across Student History Depth")
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=5, frameon=False)
    fig1.tight_layout()
    save_fig(fig1, "fig11_adaptive_model_weights", alias_png="adaptive_model_weights.png")

    # Fig 12: History-Length MAE, BiLSTM weight, Norm Conformal Coverage
    fig2, axes = plt.subplots(1, 2, figsize=(11.0, 4.4))
    xh = np.arange(len(df_h))
    w = 0.25
    axes[0].bar(xh - w, df_h["Stack5_MAE"], width=w, label="Fixed Stacking-5", color="#2563eb")
    axes[0].bar(xh, df_h["HAUS_MAE"], width=w, label="HAUS-SAPFS", color="#e11d48")
    axes[0].bar(xh + w, df_h["BiLSTM_MAE"], width=w, label="Solo BiLSTM-Attn", color="#7c3aed")
    axes[0].set_xticks(xh); axes[0].set_xticklabels(df_h["History_Subgroup"], rotation=15, ha="right")
    axes[0].set_ylabel("MAE (SGPA, Lower = Better)"); axes[0].set_title("Forecast Error vs Available Semester History")
    axes[0].legend()

    axes[1].plot(xh, df_h["Norm_Conf90_Cov"] * 100, marker="o", lw=2.2, color="#16a34a", label="Norm Conformal 90% Cov (%)")
    axes[1].plot(xh, df_h["Fixed_Conf90_Cov"] * 100, marker="s", lw=2.0, ls="--", color="#64748b", label="Fixed Conformal 90% Cov (%)")
    axes[1].axhline(90.0, color="#dc2626", ls=":", lw=1.2, label="Nominal 90% Target")
    axes[1].set_xticks(xh); axes[1].set_xticklabels(df_h["History_Subgroup"], rotation=15, ha="right")
    axes[1].set_ylim(75, 100); axes[1].set_ylabel("Empirical Coverage (%)")
    axes[1].set_title("90% Conformal Coverage Across History Subgroups")
    axes[1].legend(fontsize=8)
    fig2.suptitle("Fig. 12. Performance & Uncertainty Calibration Across Student History Lengths (L=1 to >=4)")
    fig2.tight_layout()
    save_fig(fig2, "fig12_history_length_analysis", alias_png="history_length_analysis.png")


def fig13_disagreement_error_analysis():
    df_d = pd.read_csv(os.path.join(TAB_DIR, "disagreement_analysis.csv"))
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.4))
    xd = np.arange(len(df_d))
    qlbl = [f"Q{i+1}\n(D={m:.3f})" for i, m in enumerate(df_d["Mean_D"])]

    axes[0].bar(xd, df_d["MAE_HAUS"], width=0.48, color="#e11d48", alpha=0.85, label="HAUS MAE")
    ax0r = axes[0].twinx()
    ax0r.plot(xd, df_d["Norm_Conf90_Width"], marker="o", color="#2563eb", lw=2.2, label="Norm 90% Width")
    ax0r.spines["top"].set_visible(False)
    axes[0].set_xticks(xd); axes[0].set_xticklabels(qlbl)
    axes[0].set_ylabel("MAE (SGPA)", color="#e11d48")
    ax0r.set_ylabel("Norm Interval Width (SGPA)", color="#2563eb")
    r_sp = df_d["Spearman_rho_D_vs_Err"].iloc[0]
    p_sp = df_d["p_value"].iloc[0]
    axes[0].set_title(f"Error & Width vs Disagreement (Spearman rho={r_sp:.3f}, p={p_sp:.2g})")

    axes[1].plot(xd, df_d["Fixed_Conf90_Cov"] * 100, marker="s", lw=2.0, ls="--", color="#64748b", label="Fixed Split 90% Cov")
    axes[1].plot(xd, df_d["Norm_Conf90_Cov"] * 100, marker="o", lw=2.2, color="#16a34a", label="Normalized 90% Cov")
    axes[1].axhline(90.0, color="#dc2626", ls=":", lw=1.2, label="Nominal 90%")
    axes[1].set_xticks(xd); axes[1].set_xticklabels(qlbl)
    axes[1].set_ylim(75, 100); axes[1].set_ylabel("Empirical Coverage (%)")
    axes[1].set_title("Conformal Coverage Stability Across Disagreement Quartiles")
    axes[1].legend(fontsize=8)
    fig.suptitle("Fig. 13. Epistemic Disagreement D(x) Diagnostic Across Test Quartiles")
    fig.tight_layout()
    save_fig(fig, "fig13_disagreement_error_analysis")


def fig14_ablation_study():
    df_a = pd.read_csv(os.path.join(TAB_DIR, "adaptive_ablation_results.csv"))
    fig, ax = plt.subplots(figsize=(10.2, 4.4))
    y = np.arange(len(df_a))
    colors = ["#16a34a" if abs(v) <= 0.0005 else ("#2563eb" if v > 0 else "#dc2626") for v in df_a["Delta_MAE_vs_HAUS"]]
    ax.barh(y, df_a["MAE"], color=colors, height=0.55)
    ax.set_yticks(y); ax.set_yticklabels(df_a["Configuration"])
    ax.invert_yaxis()
    ax.set_xlim(df_a["MAE"].min() - 0.01, df_a["MAE"].max() + 0.018)
    ax.set_xlabel("MAE (SGPA, Lower = Better)")
    ax.set_title("Fig. 14. HAUS-SAPFS Component Ablation Study (Seed 42 Held-Out Split)")
    for yi, (mae, d, f1) in enumerate(zip(df_a["MAE"], df_a["Delta_MAE_vs_HAUS"], df_a["AtRisk_F1"])):
        ax.text(mae + 0.0006, yi, f"{mae:.4f} (dMAE={d:+.4f}, F1={f1:.4f})", va="center", fontsize=8.2)
    fig.tight_layout()
    save_fig(fig, "fig14_ablation_study")


def fig15_statistical_significance():
    df_s = pd.read_csv(os.path.join(TAB_DIR, "adaptive_statistical_tests.csv"))
    fig, ax = plt.subplots(figsize=(10.0, 4.4))
    y = np.arange(len(df_s))
    diffs = df_s["Mean_Diff_Comp_Minus_HAUS"].values
    err_lo = np.maximum(0.0, diffs - df_s["CI95_Lo"].values)
    err_hi = np.maximum(0.0, df_s["CI95_Hi"].values - diffs)
    ax.errorbar(diffs, y, xerr=[err_lo, err_hi], fmt="o", color="#2563eb", ecolor="#64748b", capsize=4, lw=1.8)
    ax.axvline(0.0, color="#dc2626", ls="--", lw=1.2)
    ax.set_yticks(y); ax.set_yticklabels(df_s["Comparison"])
    ax.invert_yaxis()
    ax.set_xlim(-0.008, (diffs + err_hi).max() * 1.48)
    ax.set_xlabel("Student-Cluster Paired MAE Difference (Comparator − HAUS-SAPFS, + = HAUS Lower Error)")
    ax.set_title("Fig. 15. Student-Cluster Paired Significance Tests with 95% Bootstrap CIs & Holm p-Values")
    tx = (diffs + err_hi).max() * 1.04
    for yi, (d, pw) in enumerate(zip(diffs, df_s["p_Wilcoxon_Holm"])):
        ax.text(tx, yi, f"diff={d:+.4f}, p_Holm={pw:.4g}", va="center", fontsize=8.2)
    fig.tight_layout()
    save_fig(fig, "fig15_statistical_significance")


def fig16_conformal_coverage_stress():
    df_c = pd.read_csv(os.path.join(TAB_DIR, "conformal_comparison.csv"))
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.8))
    x = np.arange(len(df_c))
    w = 0.25
    axes[0].bar(x - w, df_c["Fixed_Cov90"] * 100, width=w, label="Fixed Split", color="#64748b")
    axes[0].bar(x, df_c["Norm_Cov90"] * 100, width=w, label="Normalized", color="#2563eb")
    axes[0].bar(x + w, df_c["Cluster_Norm_Cov90"] * 100, width=w, label="Cluster-Norm", color="#16a34a")
    axes[0].axhline(90.0, color="#dc2626", ls=":", lw=1.2, label="Nominal 90%")
    axes[0].set_xticks(x); axes[0].set_xticklabels(df_c["Scenario"], rotation=22, ha="right", fontsize=8)
    axes[0].set_ylim(55, 112); axes[0].set_ylabel("Empirical Coverage (%)"); axes[0].set_title("90% Interval Coverage Under Shift & Subgroups")
    axes[0].legend(loc="upper center", ncol=4, fontsize=7.5)

    axes[1].bar(x - w, df_c["Fixed_Width90"], width=w, label="Fixed Split", color="#64748b")
    axes[1].bar(x, df_c["Norm_Width90"], width=w, label="Normalized", color="#2563eb")
    axes[1].bar(x + w, df_c["Cluster_Norm_Width90"], width=w, label="Cluster-Norm", color="#16a34a")
    axes[1].set_xticks(x); axes[1].set_xticklabels(df_c["Scenario"], rotation=22, ha="right", fontsize=8)
    axes[1].set_ylim(0, df_c["Cluster_Norm_Width90"].max() * 1.22)
    axes[1].set_ylabel("Mean Interval Width (SGPA)"); axes[1].set_title("Mean Prediction Interval Width")
    axes[1].legend(loc="upper center", ncol=3, fontsize=7.5)
    fig.suptitle("Fig. 16. Fixed vs Normalized Heteroscedastic vs Student-Cluster Conformal Intervals")
    fig.tight_layout()
    save_fig(fig, "fig16_conformal_coverage_stress")


def fig17_uncertainty_policy_triage():
    df_u = pd.read_csv(os.path.join(TAB_DIR, "uncertainty_policy_comparison.csv"))
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.4))
    scenarios = df_u["Scenario"].unique().tolist()
    x = np.arange(len(scenarios))
    base = df_u[df_u["Policy"].str.contains("Baseline")].set_index("Scenario").loc[scenarios]
    triage = df_u[df_u["Policy"].str.contains("Triage")].set_index("Scenario").loc[scenarios]
    w = 0.32
    axes[0].bar(x - w/2, base["fnr"] * 100, width=w, label="Fixed Threshold FNR (%)", color="#94a3b8")
    axes[0].bar(x + w/2, triage["fnr_with_triage"] * 100, width=w, label="Uncertainty Triage FNR (%)", color="#16a34a")
    axes[0].set_xticks(x); axes[0].set_xticklabels(scenarios)
    axes[0].set_ylabel("Missed At-Risk Student Rate (FNR %)"); axes[0].set_title("Missed True At-Risk Students (Lower = Better)")
    axes[0].legend(fontsize=8)

    axes[1].bar(x - w/2, base["review_workload_pct"], width=w, label="Fixed Threshold Workload (%)", color="#94a3b8")
    axes[1].bar(x + w/2, triage["priority_plus_manual_workload_pct"], width=w, label="Triage Priority+Manual Workload (%)", color="#2563eb")
    axes[1].set_xticks(x); axes[1].set_xticklabels(scenarios)
    axes[1].set_ylabel("Counselor Review Workload (%)"); axes[1].set_title("Triage Workload vs Fixed Threshold")
    axes[1].legend(fontsize=8)
    fig.suptitle("Fig. 17. Operational Early-Warning Triage Under Clean & 20% Missing Data")
    fig.tight_layout()
    save_fig(fig, "fig17_uncertainty_policy_triage")


def fig18_calibration_reliability():
    from sklearn.calibration import calibration_curve
    df_p = pd.read_csv(os.path.join(PRED_DIR, "test_predictions.csv"))
    y_bin = df_p["y_true_at_risk"].values
    p_iso = df_p["calibrated_risk_prob_iso"].values
    p_platt = df_p["calibrated_risk_prob_platt"].values
    p_uncal = np.clip((6.0 - df_p["pred_haus_full"].values) / 4.0 + 0.5, 0.0, 1.0)

    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.4))
    for lbl, probs, col, mk in [
        ("Uncalibrated Linear Margin", p_uncal, "#94a3b8", "^"),
        ("Platt Logistic Calibrated", p_platt, "#0891b2", "s"),
        ("Isotonic Calibrated HAUS", p_iso, "#16a34a", "o"),
    ]:
        fpos, mpred = calibration_curve(y_bin, np.clip(probs, 1e-6, 1 - 1e-6), n_bins=10)
        axes[0].plot(mpred, fpos, marker=mk, lw=2.0, color=col, label=lbl)
    axes[0].plot([0, 1], [0, 1], "k--", lw=1.0, label="Perfect Calibration")
    axes[0].set_xlabel("Mean Predicted At-Risk Probability"); axes[0].set_ylabel("Observed At-Risk Fraction")
    axes[0].set_title("Reliability Diagram (Seed 42 Test)"); axes[0].legend(fontsize=8)

    from sklearn.metrics import roc_curve, auc
    for lbl, col_name, col in [
        ("Persistence Baseline", "pred_persistence", "#94a3b8"),
        ("Best Individual Tree (CB)", "pred_catboost", "#0891b2"),
        ("Fixed Ridge Stacking-5", "pred_stacking_5", "#2563eb"),
        ("HAUS-SAPFS Isotonic", "calibrated_risk_prob_iso", "#e11d48"),
    ]:
        score = df_p[col_name].values if "prob" in col_name else np.clip(1.0 - df_p[col_name].values / 10.0, 0.0, 1.0)
        fpr, tpr, _ = roc_curve(y_bin, score)
        axes[1].plot(fpr, tpr, lw=2.0, color=col, label=f"{lbl} (AUC={auc(fpr, tpr):.3f})")
    axes[1].plot([0, 1], [0, 1], "k:", lw=1.0)
    axes[1].set_xlabel("False Positive Rate"); axes[1].set_ylabel("True Positive Rate")
    axes[1].set_title("At-Risk Detection ROC Curves (SGPA < 6.0)"); axes[1].legend(fontsize=8)
    fig.suptitle("Fig. 18. Risk Probability Calibration Reliability & ROC Discrimination")
    fig.tight_layout()
    save_fig(fig, "fig18_calibration_reliability")


def fig19_oulad_temporal_cutoffs():
    df_o = pd.read_csv(os.path.join(TAB_DIR, "external_validation_comparison.csv"))
    sub = df_o[df_o["Split_Protocol"] == "Student-Disjoint (70/15/15)"].copy()
    models_plot = ["LogisticRegression", "RandomForest", "XGBoost", "LightGBM", "CatBoost", "BiLSTM-Attention", "Fixed_Stacking_5", "HAUS_SAPFS_Adaptive"]
    sub = sub[sub["Model"].isin(models_plot)]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6))
    for wk, col, mk in [(4, "#94a3b8", "^"), (8, "#2563eb", "s"), (12, "#16a34a", "o")]:
        wdf = sub[sub["Cutoff_Week"] == wk].set_index("Model").reindex(models_plot)
        axes[0].plot(range(len(models_plot)), wdf["ROC_AUC"], marker=mk, lw=2.0, color=col, label=f"Week {wk} (Day<={wk*7})")
        axes[1].plot(range(len(models_plot)), wdf["AtRisk_F1"], marker=mk, lw=2.0, color=col, label=f"Week {wk} (Day<={wk*7})")
    for ax, ttl, yl in [(axes[0], "Early-Warning ROC-AUC by Cutoff", "ROC-AUC"), (axes[1], "Early-Warning At-Risk F1 by Cutoff", "At-Risk F1")]:
        ax.set_xticks(range(len(models_plot)))
        ax.set_xticklabels(models_plot, rotation=28, ha="right", fontsize=8)
        ax.set_ylabel(yl); ax.set_title(ttl); ax.legend(fontsize=8)
    fig.suptitle("Fig. 19. Real-World OULAD (N=32,593) Longitudinal Validation Across Weeks 4, 8, and 12")
    fig.tight_layout()
    save_fig(fig, "fig19_oulad_temporal_cutoffs")


def fig20_reproduced_sota_comparison():
    df_r = pd.read_csv(os.path.join(TAB_DIR, "reproduced_sota_comparison.csv"))
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.6))
    s_sapfs = df_r[df_r["Dataset"].str.contains("SAPFS")].copy()
    x1 = np.arange(len(s_sapfs))
    axes[0].bar(x1 - 0.18, s_sapfs["MAE"], width=0.35, color="#2563eb", label="MAE")
    axes[0].bar(x1 + 0.18, s_sapfs["AtRisk_F1"], width=0.35, color="#16a34a", label="At-Risk F1")
    axes[0].set_xticks(x1); axes[0].set_xticklabels([m.split("[")[0].strip() for m in s_sapfs["Method"]], rotation=22, ha="right", fontsize=8)
    axes[0].set_ylabel("Score"); axes[0].set_title("SAPFS Seed 42 Split (Identical Conditions)"); axes[0].legend(fontsize=8)

    s_oulad = df_r[df_r["Dataset"].str.contains("OULAD")].copy()
    x2 = np.arange(len(s_oulad))
    axes[1].bar(x2 - 0.18, s_oulad["ROC_AUC"], width=0.35, color="#e11d48", label="ROC-AUC")
    axes[1].bar(x2 + 0.18, s_oulad["AtRisk_F1"], width=0.35, color="#7c3aed", label="At-Risk F1")
    axes[1].set_xticks(x2); axes[1].set_xticklabels([m.split("[")[0].strip() for m in s_oulad["Method"]], rotation=22, ha="right", fontsize=8)
    axes[1].set_ylim(0.5, 1.0); axes[1].set_ylabel("Score"); axes[1].set_title("OULAD Week 8 Causal Split (Identical Conditions)"); axes[1].legend(fontsize=8)
    fig.suptitle("Fig. 20. Fair Local Reproduction of Competing 2025–2026 SOTA Methods")
    fig.tight_layout()
    save_fig(fig, "fig20_reproduced_sota_comparison", alias_png="reproduced_sota_comparison.png")


def fig21_and_fig22_temporal_explainability():
    df_tf = pd.read_csv(os.path.join(TAB_DIR, "temporal_explainability_results.csv"))
    top12 = df_tf.head(12)

    # Fig 21: Top 12 BiLSTM Integrated Gradients Features (Mean vs Zero baseline)
    fig1, ax1 = plt.subplots(figsize=(10.0, 4.6))
    y = np.arange(len(top12))
    h = 0.36
    ax1.barh(y - h/2, top12["Total_MeanAbs_IG_MeanBase"], height=h, color="#7c3aed", label="Training-Mean Baseline (Mask-Aware)")
    ax1.barh(y + h/2, top12["Total_MeanAbs_IG_ZeroBase"], height=h, color="#0891b2", label="Zero Baseline")
    ax1.set_yticks(y); ax1.set_yticklabels(top12["Feature"])
    ax1.invert_yaxis()
    ax1.set_xlabel("Total Mean |Integrated Gradients| Attribution")
    ax1.set_title("Fig. 21. BiLSTM-Attention Global Temporal Attribution & Baseline Sensitivity")
    ax1.legend()
    fig1.tight_layout()
    save_fig(fig1, "fig21_temporal_feature_attribution", alias_png="temporal_feature_attribution.png")

    # Fig 22: Feature x Timestep (t-3 .. t) Heatmap
    top10 = df_tf.head(10)
    mat = top10[["t_minus_3_abs", "t_minus_2_abs", "t_minus_1_abs", "t_current_abs"]].values
    fig2, ax2 = plt.subplots(figsize=(8.6, 5.0))
    im = ax2.imshow(mat, cmap="YlGnBu", aspect="auto")
    ax2.set_xticks(range(4)); ax2.set_xticklabels(["t - 3", "t - 2", "t - 1", "t (Current)"])
    ax2.set_yticks(range(len(top10))); ax2.set_yticklabels(top10["Feature"])
    for r in range(mat.shape[0]):
        for c in range(mat.shape[1]):
            val = mat[r, c]
            txt_c = "white" if val > mat.max() * 0.55 else "black"
            ax2.text(c, r, f"{val:.4f}", ha="center", va="center", color=txt_c, fontsize=8)
    cbar = fig2.colorbar(im, ax=ax2); cbar.set_label("Mean |IG(t, f)|")
    ax2.set_title("Fig. 22. Temporal Attribution Heatmap Across Rolling Semesters (t-3 to t)")
    fig2.tight_layout()
    save_fig(fig2, "fig22_semester_attribution_heatmap", alias_png="semester_attribution_heatmap.png")


def fig23_hybrid_explanation_waterfall():
    summary = json.load(open(os.path.join(LOG_DIR, "explainability_subgroups_summary.json")))
    cases = summary.get("case_studies", [])
    n_c = max(1, min(2, len(cases)))
    fig, axes = plt.subplots(1, n_c, figsize=(11.5 if n_c == 2 else 7.0, 4.6))
    if n_c == 1:
        axes = [axes]
    for ci in range(n_c):
        c = cases[ci]
        top = c["top_joint_attributions"][:8]
        feats = [x["feature"] for x in top]
        jvals = [x["joint_attr"] for x in top]
        lvals = [x["linear_hybrid_attr"] for x in top]
        y = np.arange(len(feats))
        axes[ci].barh(y - 0.18, jvals, height=0.35, color="#e11d48", label="Joint HAUS Perturbation (incl. Gate Shift)")
        axes[ci].barh(y + 0.18, lvals, height=0.35, color="#2563eb", label="Linear Gate-Weighted (TreeSHAP+IG)")
        axes[ci].axvline(0.0, color="#334155", lw=1.0)
        axes[ci].set_yticks(y); axes[ci].set_yticklabels(feats, fontsize=8)
        axes[ci].invert_yaxis()
        axes[ci].set_xlabel("Attribution Contribution (SGPA Scale)")
        axes[ci].set_title(f"Student #{c['student_id']} (Sem {c['semester']}, Pred={c['haus_pred_sgpa']:.2f}, True={c['true_next_sgpa']:.2f})")
        axes[ci].legend(fontsize=7.5)
    fig.suptitle("Fig. 23. Individual HAUS End-to-End Attribution vs Additive Linear TreeSHAP+IG")
    fig.tight_layout()
    save_fig(fig, "fig23_hybrid_explanation_waterfall", alias_png="hybrid_explanation_waterfall.png")


def fig24_subgroup_fairness_audit():
    df_s = pd.read_csv(os.path.join(TAB_DIR, "subgroups_and_fairness.csv"))
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.8))
    y = np.arange(len(df_s))
    axes[0].barh(y, df_s["MAE"], color="#2563eb", height=0.58)
    axes[0].set_yticks(y); axes[0].set_yticklabels(df_s["Subgroup"], fontsize=8)
    axes[0].invert_yaxis(); axes[0].set_xlabel("MAE (SGPA)")
    axes[0].set_title("Subgroup Error Consistency")

    covs = df_s["NormConf90_Cov"].values * 100
    cols = ["#16a34a" if c >= 85 else "#ea580c" for c in covs]
    axes[1].barh(y, covs, color=cols, height=0.58)
    axes[1].axvline(90.0, color="#dc2626", ls=":", lw=1.3, label="Nominal 90%")
    axes[1].set_yticks(y); axes[1].set_yticklabels([""] * len(y))
    axes[1].invert_yaxis(); axes[1].set_xlim(50, 105)
    axes[1].set_xlabel("Normalized Conformal 90% Coverage (%)")
    axes[1].set_title("Subgroup Conformal Calibration Equity"); axes[1].legend(fontsize=8)
    fig.suptitle("Fig. 24. Cross-Subgroup Performance & Conformal Coverage Equity Audit")
    fig.tight_layout()
    save_fig(fig, "fig24_subgroup_fairness_audit")


def fig25_training_robustness_pareto():
    df_c = pd.read_csv(os.path.join(TAB_DIR, "adaptive_model_comparison.csv")).iloc[:7]
    df_r = pd.read_csv(os.path.join(TAB_DIR, "robustness_analysis.csv"))
    fig, axes = plt.subplots(1, 2, figsize=(11.2, 4.4))

    # Left: Missingness Stress Degradation (from robustness_analysis.csv)
    if "Scenario" in df_r.columns and "MAE" in df_r.columns:
        sub_r = df_r.head(6)
        xr = np.arange(len(sub_r))
        axes[0].plot(xr, sub_r["MAE"], marker="o", lw=2.0, color="#e11d48")
        axes[0].set_xticks(xr); axes[0].set_xticklabels(sub_r["Scenario"], rotation=22, ha="right", fontsize=8)
        axes[0].set_ylabel("MAE (SGPA)"); axes[0].set_title("Robustness Under Missingness & Noise Shift")
    else:
        axes[0].text(0.5, 0.5, "Robustness Table Loaded", ha="center")

    # Right: Accuracy-vs-Latency Pareto
    lat = df_c["Infer_Time_ms"].values
    mae = df_c["mae_mean"].values
    lbls = [c.split(".", 1)[-1].strip() for c in df_c["Configuration"]]
    axes[1].scatter(lat, mae, s=85, c="#2563eb", zorder=5)
    for xi, yi, lb in zip(lat, mae, lbls):
        axes[1].annotate(lb[:18], (xi, yi), xytext=(5, 4), textcoords="offset points", fontsize=7.5)
    axes[1].set_xlabel("Mean Inference Latency (ms / Test Cohort)"); axes[1].set_ylabel("5-Seed MAE (SGPA)")
    axes[1].set_title("Compute Latency vs Forecast Error Pareto Frontier")
    fig.suptitle("Fig. 25. Robustness Stress Degradation & Accuracy–Latency Tradeoff")
    fig.tight_layout()
    save_fig(fig, "fig25_training_robustness_pareto")


def main():
    steps = [
        ("fig01", fig01_system_architecture),
        ("fig02", fig02_leakage_free_pipeline),
        ("fig03", fig03_hybrid_adaptive_stacking),
        ("fig04", fig04_bilstm_attention),
        ("fig05", fig05_uncertainty_triage_workflow),
        ("fig06", fig06_hybrid_explainability_pipeline),
        ("fig07", fig07_validation_protocols_overview),
        ("fig08", fig08_leakage_diagnostic),
        ("fig09+fig10", fig09_and_fig10_adaptive_comparison),
        ("fig11+fig12", fig11_and_fig12_history_and_weights),
        ("fig13", fig13_disagreement_error_analysis),
        ("fig14", fig14_ablation_study),
        ("fig15", fig15_statistical_significance),
        ("fig16", fig16_conformal_coverage_stress),
        ("fig17", fig17_uncertainty_policy_triage),
        ("fig18", fig18_calibration_reliability),
        ("fig19", fig19_oulad_temporal_cutoffs),
        ("fig20", fig20_reproduced_sota_comparison),
        ("fig21+fig22", fig21_and_fig22_temporal_explainability),
        ("fig23", fig23_hybrid_explanation_waterfall),
        ("fig24", fig24_subgroup_fairness_audit),
        ("fig25", fig25_training_robustness_pareto),
    ]
    failed = []
    for name, fn in steps:
        try:
            fn()
            print(f"[OK] Generated {name}")
        except Exception as exc:
            failed.append((name, str(exc)))
            print(f"[WARN] Failed {name}: {exc}")
    print(f"Figure suite finished. Total failed={len(failed)}")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
