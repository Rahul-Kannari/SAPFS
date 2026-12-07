"""
SAPFS Phase II — External Real-World Longitudinal Validation on OULAD (UCI #349)
License: CC BY 4.0 (Kuzilek et al., Scientific Data, 2017)

Strictly leakage-free binary Early Academic Risk Prediction:
  Target: At-Risk (Final Result in {'Fail', 'Withdrawn'}) = 1 vs Success ({'Pass', 'Distinction'}) = 0
  Reported strictly as binary classification (never fabricated GPA).

Temporal Cutoffs Evaluated (zeros out all post-cutoff clicks, assessments, & unregistration dates):
  - Week 4  (Days <= 28)
  - Week 8  (Days <= 56)
  - Week 12 (Days <= 84)

Validation Splits:
  1. Student-Disjoint Holdout (GroupShuffleSplit on id_student: 70% train / 15% cal / 15% test)
  2. Chronological Presentation Holdout (Train 2013B/2013J -> Cal/Test 2014B/2014J, student-disjoint filtered)

Models Benchmarked (Identical Splits):
  - Logistic Regression
  - Random Forest
  - XGBoost
  - LightGBM
  - CatBoost
  - Masked LSTM (weekly VLE + cumulative assessment sequence)
  - Masked BiLSTM-Attention (weekly VLE + cumulative assessment sequence)
  - Fixed OOF Ensemble Stacking (5-model Logistic meta-learner)
  - HAUS-SAPFS Adaptive Probability Stacking (stage, completeness, click volatility, base disagreement)
"""
import os
import sys
import json
import time
import logging
import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupShuffleSplit, GroupKFold
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, precision_score, recall_score,
    f1_score, roc_auc_score, average_precision_score, brier_score_loss
)
from sklearn.calibration import calibration_curve

sys.path.insert(0, os.path.dirname(__file__))
from agents.haus_stacking_agent import HistoryAdaptiveGatingRegressor, compute_disagreement_metrics

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _compute_cls_metrics(y_true: np.ndarray, y_prob: np.ndarray, thr: float = 0.50) -> dict:
    y_true = np.asarray(y_true, dtype=int)
    y_prob = np.clip(np.asarray(y_prob, dtype=float), 1e-6, 1.0 - 1e-6)
    y_pred = (y_prob >= thr).astype(int)
    fpos, mpred = calibration_curve(y_true, y_prob, n_bins=10, strategy="uniform")
    ece = float(np.mean(np.abs(fpos - mpred))) if len(fpos) else 0.0
    return {
        "Accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "Balanced_Acc": round(float(balanced_accuracy_score(y_true, y_pred)), 4),
        "Precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "Recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "AtRisk_F1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "ROC_AUC": round(float(roc_auc_score(y_true, y_prob)), 4),
        "PR_AUC": round(float(average_precision_score(y_true, y_prob)), 4),
        "Brier": round(float(brier_score_loss(y_true, y_prob)), 4),
        "ECE": round(ece, 4),
    }


def load_oulad_raw(oulad_dir: str):
    si = pd.read_csv(os.path.join(oulad_dir, "studentInfo.csv"), na_values=["?"])
    sr = pd.read_csv(os.path.join(oulad_dir, "studentRegistration.csv"), na_values=["?"])
    sa = pd.read_csv(os.path.join(oulad_dir, "studentAssessment.csv"), na_values=["?"])
    ass = pd.read_csv(os.path.join(oulad_dir, "assessments.csv"), na_values=["?"])
    vle = pd.read_csv(os.path.join(oulad_dir, "vle.csv"), na_values=["?"])
    sv = pd.read_csv(os.path.join(oulad_dir, "studentVle.csv"), na_values=["?"])

    # Keep only module registration date (strictly NO date_unregistration to prevent outcome leakage)
    df_base = si.merge(
        sr[["code_module", "code_presentation", "id_student", "date_registration"]],
        on=["code_module", "code_presentation", "id_student"],
        how="left",
    )
    df_base["y_at_risk"] = df_base["final_result"].isin(["Fail", "Withdrawn"]).astype(int)
    df_base["instance_key"] = (
        df_base["code_module"].astype(str) + "_"
        + df_base["code_presentation"].astype(str) + "_"
        + df_base["id_student"].astype(str)
    )
    sv = sv.merge(vle[["id_site", "code_module", "code_presentation", "activity_type"]],
                  on=["id_site", "code_module", "code_presentation"], how="left")
    sa_full = sa.merge(ass[["id_assessment", "code_module", "code_presentation", "assessment_type", "date", "weight"]],
                       on="id_assessment", how="left")
    sa_full = sa_full.rename(columns={"date": "due_date"})
    return df_base, sv, sa_full


def build_oulad_cutoff_dataset(df_base: pd.DataFrame, sv: pd.DataFrame, sa_full: pd.DataFrame, cutoff_weeks: int = 8):
    """
    Construct strictly causal tabular + weekly sequence representation at cutoff_weeks (days <= cutoff_weeks*7).
    """
    cutoff_day = cutoff_weeks * 7
    n = len(df_base)
    keys = df_base[["code_module", "code_presentation", "id_student"]]

    # 1. Pre-cutoff VLE clicks (date <= cutoff_day)
    sv_cut = sv[sv["date"] <= cutoff_day].copy()
    sv_cut["week_bin"] = np.clip(np.floor(sv_cut["date"] / 7.0).astype(int) + 2, 0, cutoff_weeks + 1)
    # T = cutoff_weeks + 2 (includes pre-start weeks -2, -1 mapped cleanly to 0, 1 up to cutoff_weeks+1)
    n_steps = cutoff_weeks + 2

    # Aggregated tabular VLE signals up to cutoff
    vle_agg = sv_cut.groupby(["code_module", "code_presentation", "id_student"]).agg(
        total_clicks=("sum_click", "sum"),
        active_days=("date", "nunique"),
        max_click_day=("sum_click", "max"),
        last_active_day=("date", "max"),
    ).reset_index()

    # Key activity types
    top_types = ["oucontent", "forumng", "quiz", "resource", "subpage", "url"]
    sv_top = sv_cut[sv_cut["activity_type"].isin(top_types)]
    act_piv = sv_top.pivot_table(
        index=["code_module", "code_presentation", "id_student"],
        columns="activity_type", values="sum_click", aggfunc="sum", fill_value=0.0
    ).reset_index()
    act_piv.columns = [c if c in ("code_module", "code_presentation", "id_student") else f"clicks_{c}" for c in act_piv.columns]

    # Weekly click totals (for temporal volatility & sequence matrix)
    wk_piv = sv_cut.pivot_table(
        index=["code_module", "code_presentation", "id_student"],
        columns="week_bin", values="sum_click", aggfunc="sum", fill_value=0.0
    )
    wk_piv = wk_piv.reindex(columns=list(range(n_steps)), fill_value=0.0)
    wk_df = wk_piv.reset_index()
    wk_cols = [f"wk_click_{w}" for w in range(n_steps)]
    wk_df.columns = ["code_module", "code_presentation", "id_student"] + wk_cols

    # 2. Pre-cutoff assessments (due_date <= cutoff_day AND date_submitted <= cutoff_day, non-banked or completed)
    sa_cut = sa_full[(sa_full["due_date"].fillna(cutoff_day + 1) <= cutoff_day) & (sa_full["date_submitted"] <= cutoff_day)].copy()
    sa_cut["lateness"] = sa_cut["date_submitted"] - sa_cut["due_date"]
    ass_agg = sa_cut.groupby(["code_module", "code_presentation", "id_student"]).agg(
        n_assess_submitted=("id_assessment", "count"),
        mean_assess_score=("score", "mean"),
        min_assess_score=("score", "min"),
        mean_lateness=("lateness", "mean"),
    ).reset_index()

    # Merge onto studentInfo base cleanly
    df = df_base.merge(vle_agg, on=["code_module", "code_presentation", "id_student"], how="left")
    df = df.merge(act_piv, on=["code_module", "code_presentation", "id_student"], how="left")
    df = df.merge(wk_df, on=["code_module", "code_presentation", "id_student"], how="left")
    df = df.merge(ass_agg, on=["code_module", "code_presentation", "id_student"], how="left")

    # Fill zero structural absences (no VLE activity before cutoff -> 0 clicks; no assessment -> flag=0)
    df["has_assess_evidence"] = (df["n_assess_submitted"].fillna(0) > 0).astype(float)
    df["has_vle_activity"] = (df["total_clicks"].fillna(0) > 0).astype(float)
    for c in ["total_clicks", "active_days", "max_click_day", "n_assess_submitted"] + [f"clicks_{t}" for t in top_types] + wk_cols:
        if c in df.columns:
            df[c] = df[c].fillna(0.0)
    df["last_active_day"] = df["last_active_day"].fillna(-14.0)
    df["mean_assess_score"] = df["mean_assess_score"].fillna(-1.0)  # explicitly missing sentinel
    df["min_assess_score"] = df["min_assess_score"].fillna(-1.0)
    df["mean_lateness"] = df["mean_lateness"].fillna(0.0)
    df["date_registration"] = df["date_registration"].fillna(0.0)

    # Weekly volatility & early-vs-recent momentum slope
    wk_mat = df[wk_cols].values.astype(float)
    df["weekly_click_std"] = np.std(wk_mat, axis=1)
    df["weekly_click_slope"] = np.mean(wk_mat[:, max(1, n_steps // 2):], axis=1) - np.mean(wk_mat[:, : max(1, n_steps // 2)], axis=1)
    df["zero_weeks_ratio"] = np.mean(wk_mat == 0, axis=1)

    # Build 3D sequence tensor X_seq of shape (N, n_steps, F_seq) strictly from cutoff weekly steps + static context
    # Channel 0: log1p(weekly clicks), Channel 1: active_flag, Channel 2: cumulative log1p clicks,
    # Channel 3: recent delta clicks, Channel 4: assessment score norm (broadcast where assessed > 0), Channel 5: prev_attempts
    seq_feats = np.zeros((n, n_steps, 6), dtype=np.float32)
    log_wk = np.log1p(np.maximum(0.0, wk_mat))
    cum_log = np.log1p(np.cumsum(np.maximum(0.0, wk_mat), axis=1))
    delta_wk = np.diff(log_wk, axis=1, prepend=0.0)
    seq_feats[:, :, 0] = log_wk
    seq_feats[:, :, 1] = (wk_mat > 0).astype(np.float32)
    seq_feats[:, :, 2] = cum_log
    seq_feats[:, :, 3] = delta_wk
    ass_norm = np.where(df["mean_assess_score"].values >= 0, df["mean_assess_score"].values / 100.0, 0.0)
    seq_feats[:, :, 4] = ass_norm[:, None]
    seq_feats[:, :, 5] = df["num_of_prev_attempts"].fillna(0).values[:, None]

    cat_cols = ["code_module", "highest_education", "imd_band", "age_band", "region", "gender", "disability"]
    num_cols = [
        "num_of_prev_attempts", "studied_credits", "date_registration",
        "total_clicks", "active_days", "max_click_day", "last_active_day",
        "n_assess_submitted", "has_assess_evidence", "has_vle_activity",
        "mean_assess_score", "min_assess_score", "mean_lateness",
        "weekly_click_std", "weekly_click_slope", "zero_weeks_ratio",
    ] + [f"clicks_{t}" for t in top_types if f"clicks_{t}" in df.columns] + wk_cols

    return df, seq_feats, cat_cols, num_cols


def _build_oulad_seq_classifier(n_steps: int, n_feat: int, arch: str = "bilstm_attention", seed: int = 42):
    import tensorflow as tf
    from tensorflow.keras.models import Model
    from tensorflow.keras.layers import Input, Masking, LSTM, Bidirectional, Dense, Dropout, Attention, Reshape
    from tensorflow.keras.optimizers import Adam

    tf.keras.utils.set_random_seed(seed)
    inp = Input(shape=(n_steps, n_feat))
    m = Masking(mask_value=0.0)(inp)
    if arch == "lstm":
        h = LSTM(48, return_sequences=True, dropout=0.25)(m)
        r = LSTM(32, return_sequences=False, dropout=0.25)(h)
    else:
        enc = Bidirectional(LSTM(48, return_sequences=True, dropout=0.25))(m)
        q = Bidirectional(LSTM(48, return_sequences=False, dropout=0.25))(enc)
        q_exp = Reshape((1, 96))(q)
        ctx = Attention(use_scale=True)([q_exp, enc])
        r = Reshape((96,))(ctx)
    x = Dense(48, activation="relu")(r)
    x = Dropout(0.25)(x)
    out = Dense(1, activation="sigmoid")(x)
    mdl = Model(inp, out)
    mdl.compile(optimizer=Adam(1e-3), loss="binary_crossentropy", metrics=["accuracy"])
    return mdl


def run_benchmark_on_split(
    df: pd.DataFrame, seq_feats: np.ndarray, cat_cols: list, num_cols: list,
    idx_tr: np.ndarray, idx_va: np.ndarray, idx_te: np.ndarray,
    split_name: str, cutoff_weeks: int, seed: int = 42, epochs: int = 12
):
    from tensorflow.keras.callbacks import EarlyStopping
    import xgboost as xgb
    import lightgbm as lgb
    from catboost import CatBoostClassifier

    pre = ColumnTransformer([
        ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), cat_cols),
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
    ])

    df_tr = df.iloc[idx_tr]
    df_va = df.iloc[idx_va]
    df_te = df.iloc[idx_te]
    y_tr = df_tr["y_at_risk"].values
    y_va = df_va["y_at_risk"].values
    y_te = df_te["y_at_risk"].values

    X_tr = pre.fit_transform(df_tr)
    X_va = pre.transform(df_va)
    X_te = pre.transform(df_te)

    # Sequence feature scaling strictly fit on training rows
    seq_tr = seq_feats[idx_tr].copy()
    seq_va = seq_feats[idx_va].copy()
    seq_te = seq_feats[idx_te].copy()
    seq_mean = seq_tr.mean(axis=(0, 1), keepdims=True)
    seq_std = seq_tr.std(axis=(0, 1), keepdims=True) + 1e-6
    seq_tr = (seq_tr - seq_mean) / seq_std
    seq_va = (seq_va - seq_mean) / seq_std
    seq_te = (seq_te - seq_mean) / seq_std

    # 1. Tabular Base Models + 4-Fold Student-Disjoint OOF on Training Set
    templates = {
        "LogisticRegression": LogisticRegression(max_iter=1000, C=0.5, random_state=seed),
        "RandomForest": RandomForestClassifier(n_estimators=180, max_depth=12, min_samples_leaf=4, n_jobs=-1, random_state=seed),
        "XGBoost": xgb.XGBClassifier(n_estimators=180, max_depth=5, learning_rate=0.05, subsample=0.85, colsample_bytree=0.8, eval_metric="logloss", n_jobs=-1, random_state=seed, verbosity=0),
        "LightGBM": lgb.LGBMClassifier(n_estimators=180, max_depth=6, learning_rate=0.05, num_leaves=31, n_jobs=-1, random_state=seed, verbose=-1),
        "CatBoost": CatBoostClassifier(iterations=220, depth=5, learning_rate=0.05, random_seed=seed, verbose=0),
    }

    stack_keys = ["RandomForest", "XGBoost", "LightGBM", "CatBoost", "BiLSTM-Attention"]
    oof_probs = {k: np.zeros(len(y_tr), dtype=float) for k in stack_keys}
    gkf = GroupKFold(n_splits=4)
    groups_tr = df_tr["id_student"].values

    for f_i, (itr_f, iva_f) in enumerate(gkf.split(X_tr, y_tr, groups=groups_tr)):
        for k in ["RandomForest", "XGBoost", "LightGBM", "CatBoost"]:
            m = clone(templates[k]).fit(X_tr[itr_f], y_tr[itr_f])
            oof_probs[k][iva_f] = m.predict_proba(X_tr[iva_f])[:, 1]
        bm = _build_oulad_seq_classifier(seq_tr.shape[1], seq_tr.shape[2], arch="bilstm_attention", seed=seed + f_i)
        bm.fit(seq_tr[itr_f], y_tr[itr_f], validation_data=(seq_tr[iva_f], y_tr[iva_f]), epochs=epochs, batch_size=256,
               callbacks=[EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True)], verbose=0)
        oof_probs["BiLSTM-Attention"][iva_f] = bm.predict(seq_tr[iva_f], verbose=0).ravel()

    # Refit all individual & base learners on full training set
    te_probs = {}
    for k, tmpl in templates.items():
        m = clone(tmpl).fit(X_tr, y_tr)
        te_probs[k] = m.predict_proba(X_te)[:, 1]

    for arch, aname in [("lstm", "LSTM"), ("bilstm_attention", "BiLSTM-Attention")]:
        sm = _build_oulad_seq_classifier(seq_tr.shape[1], seq_tr.shape[2], arch=arch, seed=seed)
        sm.fit(seq_tr, y_tr, validation_data=(seq_va, y_va), epochs=epochs + 2, batch_size=256,
               callbacks=[EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True)], verbose=0)
        te_probs[aname] = sm.predict(seq_te, verbose=0).ravel()

    # Fixed Logistic Meta-Stacking on OOF probabilities
    F_oof = np.column_stack([oof_probs[k] for k in stack_keys])
    F_te = np.column_stack([te_probs[k] for k in stack_keys])
    fixed_meta = LogisticRegression(C=1.0, max_iter=500).fit(F_oof, y_tr)
    te_probs["Fixed_Stacking_5"] = fixed_meta.predict_proba(F_te)[:, 1]

    # Proposed HAUS-SAPFS Adaptive Probability Stacking
    def build_z_oulad(df_sub: pd.DataFrame, prob_mat: np.ndarray) -> np.ndarray:
        dis = compute_disagreement_metrics(prob_mat)
        return np.column_stack([
            np.full(len(df_sub), cutoff_weeks / 12.0),
            df_sub["has_assess_evidence"].values,
            df_sub["has_vle_activity"].values,
            1.0 - df_sub["zero_weeks_ratio"].values,
            np.log1p(df_sub["weekly_click_std"].values),
            dis["disagreement_d"],
            dis["tree_seq_gap"],
        ])

    Z_oof = build_z_oulad(df_tr, F_oof)
    Z_te = build_z_oulad(df_te, F_te)
    haus_cls = HistoryAdaptiveGatingRegressor(stack_keys, task="classification", l2_reg=25.0, entropy_reg=0.005, seed=seed)
    haus_cls.fit(F_oof, Z_oof, y_tr)
    p_haus, w_haus = haus_cls.predict(F_te, Z_te, clip_range=(1e-6, 1.0 - 1e-6))
    te_probs["HAUS_SAPFS_Adaptive"] = p_haus

    rows = []
    for mname in ["LogisticRegression", "RandomForest", "XGBoost", "LightGBM", "CatBoost", "LSTM", "BiLSTM-Attention", "Fixed_Stacking_5", "HAUS_SAPFS_Adaptive"]:
        met = _compute_cls_metrics(y_te, te_probs[mname])
        rows.append({
            "Dataset": "OULAD (UCI #349)",
            "Split_Protocol": split_name,
            "Cutoff_Week": cutoff_weeks,
            "Cutoff_Day": cutoff_weeks * 7,
            "N_Train": len(y_tr),
            "N_Test": len(y_te),
            "Test_AtRisk_Prevalence": round(float(y_te.mean()), 4),
            "Model": mname,
            **met,
            "Mean_BiLSTM_GateWeight": round(float(np.mean(w_haus[:, 4])), 4) if mname == "HAUS_SAPFS_Adaptive" else None,
        })

    # Export OULAD Week-8 Student-Disjoint test predictions & demographic fairness breakdown
    if cutoff_weeks == 8 and "Student-Disjoint" in split_name:
        root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        preds_dir = os.path.join(root_dir, "research_outputs", "predictions")
        tables_dir = os.path.join(root_dir, "research_outputs", "tables")
        os.makedirs(preds_dir, exist_ok=True)
        os.makedirs(tables_dir, exist_ok=True)

        pred_out = pd.DataFrame({
            "id_student": df_te["id_student"].values,
            "code_module": df_te["code_module"].values,
            "code_presentation": df_te["code_presentation"].values,
            "gender": df_te["gender"].values,
            "disability": df_te["disability"].values,
            "age_band": df_te["age_band"].values,
            "has_assess_evidence": df_te["has_assess_evidence"].values,
            "has_vle_activity": df_te["has_vle_activity"].values,
            "y_true_at_risk": y_te,
            "prob_fixed_stack5": np.round(te_probs["Fixed_Stacking_5"], 5),
            "prob_haus_adaptive": np.round(te_probs["HAUS_SAPFS_Adaptive"], 5),
            "prob_bilstm_attention": np.round(te_probs["BiLSTM-Attention"], 5),
            "w_bilstm": np.round(w_haus[:, 4], 5),
        })
        pred_out.to_csv(os.path.join(preds_dir, "oulad_week8_test_predictions.csv"), index=False)

        fair_rows = []
        for grp_col in ["gender", "disability", "age_band"]:
            for gval in sorted(df_te[grp_col].dropna().unique()):
                msk = (df_te[grp_col].values == gval)
                if np.sum(msk) < 15:
                    continue
                yg = y_te[msk]
                for m_lbl, p_arr in [("Fixed_Stacking_5", te_probs["Fixed_Stacking_5"][msk]), ("HAUS_SAPFS_Adaptive", te_probs["HAUS_SAPFS_Adaptive"][msk])]:
                    m_met = _compute_cls_metrics(yg, p_arr)
                    yhat_g = (p_arr >= 0.5).astype(int)
                    tn_g = int(np.sum((yg == 0) & (yhat_g == 0)))
                    fp_g = int(np.sum((yg == 0) & (yhat_g == 1)))
                    fpr_g = fp_g / max(1, (fp_g + tn_g))
                    fair_rows.append({
                        "Dataset": "OULAD Week 8 Student-Disjoint (Test)",
                        "Attribute": grp_col,
                        "Subgroup": str(gval),
                        "Model": m_lbl,
                        "N": int(np.sum(msk)),
                        "AtRisk_Prevalence": round(float(yg.mean()), 4),
                        "TPR_Recall": m_met["Recall"],
                        "FPR": round(float(fpr_g), 4),
                        "AtRisk_F1": m_met["AtRisk_F1"],
                        "ROC_AUC": m_met["ROC_AUC"],
                        "Brier": m_met["Brier"],
                    })
        pd.DataFrame(fair_rows).to_csv(os.path.join(tables_dir, "oulad_subgroups_fairness.csv"), index=False)
    return rows, haus_cls.get_summary(Z_te)


def main(epochs: int = 10):
    t0 = time.time()
    ml_dir = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(ml_dir, ".."))
    oulad_dir = os.path.join(root, "research_outputs", "external_data", "oulad")
    tables_dir = os.path.join(root, "research_outputs", "tables")
    os.makedirs(tables_dir, exist_ok=True)

    logger.info("[OULAD] Loading raw CSV tables...")
    df_base, sv, sa_full = load_oulad_raw(oulad_dir)

    all_rows = []
    gate_summaries = {}

    for wk in [4, 8, 12]:
        logger.info(f"[OULAD] Building strictly causal features for Cutoff Week {wk} (Day <= {wk*7})...")
        df_c, seq_c, cat_cols, num_cols = build_oulad_cutoff_dataset(df_base, sv, sa_full, cutoff_weeks=wk)

        # Split 1: Student-Disjoint 70/15/15 Holdout
        gss1 = GroupShuffleSplit(n_splits=1, test_size=0.15, random_state=42)
        idx_trva, idx_te = next(gss1.split(df_c, df_c["y_at_risk"], groups=df_c["id_student"]))
        gss2 = GroupShuffleSplit(n_splits=1, test_size=0.1765, random_state=42)
        sub_tr, sub_va = next(gss2.split(df_c.iloc[idx_trva], df_c.iloc[idx_trva]["y_at_risk"], groups=df_c.iloc[idx_trva]["id_student"]))
        idx_tr = idx_trva[sub_tr]
        idx_va = idx_trva[sub_va]

        # Assert zero student overlap
        s_tr = set(df_c.iloc[idx_tr]["id_student"])
        s_va = set(df_c.iloc[idx_va]["id_student"])
        s_te = set(df_c.iloc[idx_te]["id_student"])
        assert len(s_tr & s_te) == 0 and len(s_tr & s_va) == 0 and len(s_va & s_te) == 0

        r_wk, gs_wk = run_benchmark_on_split(df_c, seq_c, cat_cols, num_cols, idx_tr, idx_va, idx_te, "Student-Disjoint (70/15/15)", wk, epochs=epochs)
        all_rows.extend(r_wk)
        gate_summaries[f"student_disjoint_wk{wk}"] = gs_wk

        # Split 2: Chronological Presentation Holdout (2013 -> 2014, removing students seen in 2013 from 2014 test!)
        if wk == 8:
            is_2013 = df_c["code_presentation"].astype(str).str.startswith("2013").values
            is_2014 = df_c["code_presentation"].astype(str).str.startswith("2014").values
            s_2013 = set(df_c.loc[is_2013, "id_student"])
            te_mask = is_2014 & (~df_c["id_student"].isin(s_2013).values)
            idx_2013 = np.where(is_2013)[0]
            gss_p = GroupShuffleSplit(n_splits=1, test_size=0.15, random_state=42)
            sp_tr, sp_va = next(gss_p.split(df_c.iloc[idx_2013], groups=df_c.iloc[idx_2013]["id_student"]))
            r_pres, gs_pres = run_benchmark_on_split(
                df_c, seq_c, cat_cols, num_cols,
                idx_2013[sp_tr], idx_2013[sp_va], np.where(te_mask)[0],
                "Presentation Chronological (2013->2014, Student-Disjoint)", wk, epochs=epochs
            )
            all_rows.extend(r_pres)
            gate_summaries["presentation_chronological_wk8"] = gs_pres

    out_csv = os.path.join(tables_dir, "external_validation_comparison.csv")
    pd.DataFrame(all_rows).to_csv(out_csv, index=False)
    with open(os.path.join(root, "research_outputs", "logs", "oulad_summary.json"), "w") as f:
        json.dump({"duration_sec": round(time.time() - t0, 2), "rows": all_rows, "gate_summaries": gate_summaries}, f, indent=2)
    print(f"OULAD EXTERNAL VALIDATION COMPLETED IN {round(time.time() - t0, 2)}s -> {out_csv}")


if __name__ == "__main__":
    main()
