"""
SAPFS Phase II (Phase 7) — Fair Local Reproduction of Competing Published SOTA Methods
Reproduces 3 competing architectures from the verified 2025-2026 literature on IDENTICAL,
leakage-free, student-disjoint splits without SMOTE/oversampling leakage or fake GPAs:

1. On SAPFS-Longitudinal-v3 (Seed 42 Student-Disjoint 70/15/15 Split):
   - Xiao et al. (2026) adapted: Tree-ensemble Ridge meta-learner (RF + CatBoost + LightGBM + XGBoost,
     OOF Ridge stacking, adapted to single-institution continuous SGPA forecasting)
   - Kalita et al. (2025) adapted: Stacked BiLSTM -> BiGRU -> BiLSTM -> Dense(64->32->BN->16->8)
     hybrid sequence network (no SMOTE oversampling, trained directly on seq_len=4 trajectories)
   - Wu et al. (2026) adapted: HistGradientBoosting + Platt/Sigmoid risk calibration on calibration split
   - Compared directly on paired test rows against SAPFS Fixed_Stacking_5 and HAUS_SAPFS_Adaptive.

2. On OULAD (UCI #349, Week 8 Student-Disjoint 70/15/15 Split):
   - Omarbekova et al. (2026) adapted: Dual-Stream 2x64 BiLSTM-Attention (temporal) + Static MLP ->
     192-unit Fusion Classifier (strictly causal <= Day 56 features only)
   - Wu et al. (2026) adapted: Calibrated HistGradientBoostingClassifier (strictly <= Day 56 features)
   - Compared directly against OULAD Fixed_Stacking_5 and HAUS_SAPFS_Adaptive, plus selective abstention coverage-risk tradeoff.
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
from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.linear_model import Ridge, LogisticRegression
from sklearn.model_selection import GroupShuffleSplit, GroupKFold
from sklearn.metrics import (
    accuracy_score, balanced_accuracy_score, precision_score, recall_score,
    f1_score, roc_auc_score, average_precision_score, brier_score_loss
)
from sklearn.calibration import calibration_curve

sys.path.insert(0, os.path.dirname(__file__))

from data_generator import generate_realistic_longitudinal_dataset
from agents.feature_engineering_agent import FeatureEngineeringAgent
from agents.ensemble_prediction_agent import EnsemblePredictionAgent
from evaluation.model_evaluator import (
    compute_regression_metrics,
    compute_classification_metrics,
    RiskProbabilityCalibrator,
)
from research_experiments_part1 import split_student_disjoint
from run_oulad_validation import load_oulad_raw, build_oulad_cutoff_dataset

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _build_kalita2025_seq_regressor(n_steps: int, n_feat: int, seed: int = 42):
    """
    Adapted from Kalita et al. (2025) Frontiers in Education (10.3389/feduc.2025.1581247):
    Deep BiLSTM -> BiGRU -> BiLSTM -> Dense(64)->Dense(32)->BatchNorm->Dense(16)->Dense(8)->Out
    Adapted from categorical dropout to continuous next-SGPA regression with Masking(0.0).
    """
    import tensorflow as tf
    from tensorflow.keras.models import Model
    from tensorflow.keras.layers import (
        Input, Masking, LSTM, GRU, Bidirectional, Dense, Dropout, BatchNormalization
    )
    from tensorflow.keras.optimizers import Adam

    tf.keras.utils.set_random_seed(seed)
    inp = Input(shape=(n_steps, n_feat))
    m = Masking(mask_value=0.0)(inp)
    x = Bidirectional(LSTM(64, return_sequences=True, dropout=0.20))(m)
    x = Bidirectional(GRU(48, return_sequences=True, dropout=0.20))(x)
    x = Bidirectional(LSTM(32, return_sequences=False, dropout=0.20))(x)
    x = Dense(64, activation="relu")(x)
    x = Dropout(0.20)(x)
    x = Dense(32, activation="relu")(x)
    x = BatchNormalization()(x)
    x = Dense(16, activation="relu")(x)
    x = Dense(8, activation="relu")(x)
    out = Dense(1, activation="linear")(x)
    mdl = Model(inp, out)
    mdl.compile(optimizer=Adam(1.5e-3), loss="mse", metrics=["mae"])
    return mdl


def _build_omarbekova2026_dual_stream(n_steps: int, n_seq_feat: int, n_static_feat: int, seed: int = 42):
    """
    Adapted from Omarbekova et al. (2026) Frontiers in AI (10.3389/frai.2026.1811886):
    Dual-Stream BiLSTM(64)x2 + Attention for weekly temporal sequence + Static MLP -> 192-unit Fusion.
    """
    import tensorflow as tf
    from tensorflow.keras.models import Model
    from tensorflow.keras.layers import (
        Input, Masking, LSTM, Bidirectional, Dense, Dropout, Attention, Reshape, Concatenate
    )
    from tensorflow.keras.optimizers import Adam

    tf.keras.utils.set_random_seed(seed)
    seq_in = Input(shape=(n_steps, n_seq_feat), name="temporal_stream")
    stat_in = Input(shape=(n_static_feat,), name="static_stream")

    m = Masking(mask_value=0.0)(seq_in)
    enc = Bidirectional(LSTM(64, return_sequences=True, dropout=0.25))(m)
    q = Bidirectional(LSTM(64, return_sequences=False, dropout=0.25))(enc)
    q_exp = Reshape((1, 128))(q)
    ctx = Attention(use_scale=True)([q_exp, enc])
    seq_vec = Reshape((128,))(ctx)

    s = Dense(128, activation="relu")(stat_in)
    s = Dropout(0.30)(s)
    s_vec = Dense(64, activation="relu")(s)

    fused = Concatenate()([seq_vec, s_vec])  # 128 + 64 = 192 units
    fused = Dense(192, activation="relu")(fused)
    fused = Dropout(0.30)(fused)
    fused = Dense(64, activation="relu")(fused)
    out = Dense(1, activation="sigmoid")(fused)

    mdl = Model([seq_in, stat_in], out)
    mdl.compile(optimizer=Adam(1e-3), loss="binary_crossentropy", metrics=["accuracy"])
    return mdl


def _cls_metrics_oulad(y_true: np.ndarray, y_prob: np.ndarray, thr: float = 0.50) -> dict:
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


def run_sapfs_sota_reproduction(root: str, seed: int = 42):
    """Run adapted Xiao (2026), Kalita (2025), and Wu (2026) on identical Seed-42 SAPFS split."""
    from tensorflow.keras.callbacks import EarlyStopping

    logger.info("[SOTA-SAPFS] Generating Seed 42 dataset & identical student-disjoint 70/15/15 split...")
    df_full = generate_realistic_longitudinal_dataset(n_students=2000, seed=seed)
    df_tr, df_va, df_te = split_student_disjoint(df_full, seed=seed)

    bp_path = os.path.join(root, "ml_service", "models", "best_hyperparams_v3.json")
    with open(bp_path) as f:
        best_params = json.load(f).get("best_params", {})

    fe = FeatureEngineeringAgent()
    tr_res = fe.run(df_tr, fit=True, generate_seqs=True, seq_len=4)
    va_res = fe.transform(df_va, generate_seqs=True, seq_len=4)
    te_res = fe.transform(df_te, generate_seqs=True, seq_len=4)
    feat_names = list(fe.fitted_features)

    X_tr = tr_res["features_df"][feat_names].values
    X_va = va_res["features_df"][feat_names].values
    X_te = te_res["features_df"][feat_names].values
    y_tr = df_tr["next_sgpa"].values
    y_va = df_va["next_sgpa"].values
    y_te = df_te["next_sgpa"].values
    y_bin_tr = (y_tr < 6.0).astype(int)
    y_bin_va = (y_va < 6.0).astype(int)

    rows = []

    # 1. Xiao et al. (2026) Adapted: 4-Tree OOF Ridge Stacker (RF + CB + LGBM + XGB)
    t0 = time.time()
    ens = EnsemblePredictionAgent(include_bilstm=False, seed=seed)
    trees = ens._build_tree_models(best_params)
    tree_keys = ["xgboost", "lightgbm", "catboost", "random_forest"]
    oof_t = {k: np.zeros(len(df_tr), dtype=float) for k in tree_keys}
    gkf = GroupKFold(n_splits=4)
    for itr, iva in gkf.split(X_tr, y_tr, groups=df_tr["student_id"].values):
        ffe = FeatureEngineeringAgent()
        fr_tr = ffe.run(df_tr.iloc[itr], fit=True, generate_seqs=False)
        fr_va = ffe.transform(df_tr.iloc[iva], generate_seqs=False)
        Xf_tr, Xf_va = fr_tr["features_df"][feat_names].values, fr_va["features_df"][feat_names].values
        for k in tree_keys:
            m = clone(trees[k]).fit(Xf_tr, y_tr[itr])
            oof_t[k][iva] = np.clip(m.predict(Xf_va), 0.0, 10.0)
    full_trees = {k: clone(trees[k]).fit(X_tr, y_tr) for k in tree_keys}
    F_oof_x = np.column_stack([oof_t[k] for k in tree_keys])
    F_va_x = np.column_stack([np.clip(full_trees[k].predict(X_va), 0.0, 10.0) for k in tree_keys])
    F_te_x = np.column_stack([np.clip(full_trees[k].predict(X_te), 0.0, 10.0) for k in tree_keys])
    ridge_x = Ridge(alpha=float(best_params.get("ridge", {}).get("alpha", 1.43))).fit(F_oof_x, y_tr)
    p_xiao_va = np.clip(ridge_x.predict(F_va_x), 0.0, 10.0)
    p_xiao_te = np.clip(ridge_x.predict(F_te_x), 0.0, 10.0)
    cal_x = RiskProbabilityCalibrator(threshold=6.0).fit(y_va, p_xiao_va)
    prob_xiao = cal_x.predict_proba(p_xiao_te, method="isotonic")
    reg_x = compute_regression_metrics(y_te, p_xiao_te)
    cls_x = compute_classification_metrics(y_te, p_xiao_te, threshold=6.0, y_prob_risk=prob_xiao)
    rows.append({
        "Dataset": "SAPFS-Longitudinal-v3 (Seed 42 Holdout)",
        "Method": "Xiao et al. (2026) Adapted [4-Tree Ridge Stacker]",
        "DOI_or_Source": "10.1007/s44163-026-02328-3",
        "N_Train": len(y_tr), "N_Test": len(y_te),
        "MAE": reg_x["mae"], "RMSE": reg_x["rmse"], "R2": reg_x["r2"],
        "TolAcc_050": reg_x["tolerance_acc_050"], "TolAcc_100": reg_x["tolerance_acc_100"],
        "AtRisk_F1": cls_x["f1_score"], "ROC_AUC": cls_x["roc_auc"], "Brier": cls_x["brier_score"],
        "Accuracy": None, "Balanced_Acc": None, "PR_AUC": None, "ECE": cls_x.get("ece"),
        "Adaptation_Notes": "Adapted to single-domain continuous SGPA (no cross-institution alignment).",
        "Duration_Sec": round(time.time() - t0, 2),
    })

    # 2. Kalita et al. (2025) Adapted: Deep BiLSTM -> BiGRU -> BiLSTM -> MLP Sequence Model
    t0 = time.time()
    X_seq_tr = tr_res["X_sequences"].astype(np.float32)
    X_seq_va = va_res["X_sequences"].astype(np.float32)
    X_seq_te = te_res["X_sequences"].astype(np.float32)
    s_mean = X_seq_tr.mean(axis=(0, 1), keepdims=True)
    s_std = X_seq_tr.std(axis=(0, 1), keepdims=True) + 1e-6
    X_seq_tr_n = np.where(X_seq_tr == 0.0, 0.0, (X_seq_tr - s_mean) / s_std)
    X_seq_va_n = np.where(X_seq_va == 0.0, 0.0, (X_seq_va - s_mean) / s_std)
    X_seq_te_n = np.where(X_seq_te == 0.0, 0.0, (X_seq_te - s_mean) / s_std)

    kal_mdl = _build_kalita2025_seq_regressor(X_seq_tr_n.shape[1], X_seq_tr_n.shape[2], seed=seed)
    kal_mdl.fit(
        X_seq_tr_n, y_tr,
        validation_data=(X_seq_va_n, y_va),
        epochs=18, batch_size=128,
        callbacks=[EarlyStopping(monitor="val_loss", patience=4, restore_best_weights=True)],
        verbose=0,
    )
    p_kal_va = np.clip(kal_mdl.predict(X_seq_va_n, verbose=0).ravel(), 0.0, 10.0)
    p_kal_te = np.clip(kal_mdl.predict(X_seq_te_n, verbose=0).ravel(), 0.0, 10.0)
    cal_k = RiskProbabilityCalibrator(threshold=6.0).fit(y_va, p_kal_va)
    prob_kal = cal_k.predict_proba(p_kal_te, method="isotonic")
    reg_k = compute_regression_metrics(y_te, p_kal_te)
    cls_k = compute_classification_metrics(y_te, p_kal_te, threshold=6.0, y_prob_risk=prob_kal)
    rows.append({
        "Dataset": "SAPFS-Longitudinal-v3 (Seed 42 Holdout)",
        "Method": "Kalita et al. (2025) Adapted [BiLSTM-BiGRU-BiLSTM]",
        "DOI_or_Source": "10.3389/feduc.2025.1581247",
        "N_Train": len(y_tr), "N_Test": len(y_te),
        "MAE": reg_k["mae"], "RMSE": reg_k["rmse"], "R2": reg_k["r2"],
        "TolAcc_050": reg_k["tolerance_acc_050"], "TolAcc_100": reg_k["tolerance_acc_100"],
        "AtRisk_F1": cls_k["f1_score"], "ROC_AUC": cls_k["roc_auc"], "Brier": cls_k["brier_score"],
        "Accuracy": None, "Balanced_Acc": None, "PR_AUC": None, "ECE": cls_k.get("ece"),
        "Adaptation_Notes": "No SMOTE oversampling; continuous SGPA regression on leakage-free seq_len=4 history.",
        "Duration_Sec": round(time.time() - t0, 2),
    })

    # 3. Wu et al. (2026) Adapted: HistGradientBoosting + Platt/Sigmoid Risk Calibration
    t0 = time.time()
    hgb_reg = HistGradientBoostingRegressor(max_iter=200, max_depth=5, learning_rate=0.04, l2_regularization=1.0, random_state=seed)
    hgb_reg.fit(X_tr, y_tr)
    p_wu_te = np.clip(hgb_reg.predict(X_te), 0.0, 10.0)

    hgb_cls = HistGradientBoostingClassifier(max_iter=200, max_depth=5, learning_rate=0.04, l2_regularization=1.0, random_state=seed)
    hgb_cls.fit(X_tr, y_bin_tr)
    raw_va_p = np.clip(hgb_cls.predict_proba(X_va)[:, 1], 1e-6, 1.0 - 1e-6)
    raw_te_p = np.clip(hgb_cls.predict_proba(X_te)[:, 1], 1e-6, 1.0 - 1e-6)
    platt = LogisticRegression(C=10.0).fit(np.log(raw_va_p / (1.0 - raw_va_p)).reshape(-1, 1), y_bin_va)
    prob_wu = platt.predict_proba(np.log(raw_te_p / (1.0 - raw_te_p)).reshape(-1, 1))[:, 1]
    reg_w = compute_regression_metrics(y_te, p_wu_te)
    cls_w = compute_classification_metrics(y_te, p_wu_te, threshold=6.0, y_prob_risk=prob_wu)
    rows.append({
        "Dataset": "SAPFS-Longitudinal-v3 (Seed 42 Holdout)",
        "Method": "Wu et al. (2026) Adapted [HGB + Platt Calibration]",
        "DOI_or_Source": "10.1371/journal.pone.0352867",
        "N_Train": len(y_tr), "N_Test": len(y_te),
        "MAE": reg_w["mae"], "RMSE": reg_w["rmse"], "R2": reg_w["r2"],
        "TolAcc_050": reg_w["tolerance_acc_050"], "TolAcc_100": reg_w["tolerance_acc_100"],
        "AtRisk_F1": cls_w["f1_score"], "ROC_AUC": cls_w["roc_auc"], "Brier": cls_w["brier_score"],
        "Accuracy": None, "Balanced_Acc": None, "PR_AUC": None, "ECE": cls_w.get("ece"),
        "Adaptation_Notes": "HGB regressor + auxiliary HGB classifier Platt-calibrated on validation fold.",
        "Duration_Sec": round(time.time() - t0, 2),
    })

    # Attach paired SAPFS Fixed_Stacking_5 & HAUS_SAPFS_Adaptive rows from saved Seed-42 predictions if present
    pred_csv = os.path.join(root, "research_outputs", "predictions", "test_predictions.csv")
    if os.path.exists(pred_csv):
        df_p = pd.read_csv(pred_csv)
        if len(df_p) == len(y_te) and "pred_stacking_5" in df_p.columns and "pred_haus_full" in df_p.columns:
            for col_p, prob_p, label in [
                ("pred_stacking_5", "prob_stack5_iso", "SAPFS Fixed Ridge Stacking-5 (Ref)"),
                ("pred_haus_full", "calibrated_risk_prob_iso", "HAUS-SAPFS Adaptive Gating (Proposed)"),
            ]:
                yhat = df_p[col_p].values
                prisk = df_p[prob_p].values if prob_p in df_p.columns else None
                rg = compute_regression_metrics(y_te, yhat)
                cl = compute_classification_metrics(y_te, yhat, threshold=6.0, y_prob_risk=prisk)
                rows.append({
                    "Dataset": "SAPFS-Longitudinal-v3 (Seed 42 Holdout)",
                    "Method": label,
                    "DOI_or_Source": "This Work (SAPFS Phase II)",
                    "N_Train": len(y_tr), "N_Test": len(y_te),
                    "MAE": rg["mae"], "RMSE": rg["rmse"], "R2": rg["r2"],
                    "TolAcc_050": rg["tolerance_acc_050"], "TolAcc_100": rg["tolerance_acc_100"],
                    "AtRisk_F1": cl["f1_score"], "ROC_AUC": cl["roc_auc"], "Brier": cl["brier_score"],
                    "Accuracy": None, "Balanced_Acc": None, "PR_AUC": None, "ECE": cl.get("ece"),
                    "Adaptation_Notes": "Evaluated on exact identical Seed 42 test_predictions.csv rows.",
                    "Duration_Sec": None,
                })
    return rows


def run_oulad_sota_reproduction(root: str, cutoff_weeks: int = 8, seed: int = 42, epochs: int = 12):
    """Run adapted Omarbekova (2026) and Wu (2026) on identical Week-8 OULAD student-disjoint split."""
    from tensorflow.keras.callbacks import EarlyStopping

    logger.info("[SOTA-OULAD] Loading OULAD Week 8 Student-Disjoint split...")
    oulad_dir = os.path.join(root, "research_outputs", "external_data", "oulad")
    df_base, sv, sa_full = load_oulad_raw(oulad_dir)
    df_c, seq_c, cat_cols, num_cols = build_oulad_cutoff_dataset(df_base, sv, sa_full, cutoff_weeks=cutoff_weeks)

    gss1 = GroupShuffleSplit(n_splits=1, test_size=0.15, random_state=seed)
    idx_trva, idx_te = next(gss1.split(df_c, df_c["y_at_risk"], groups=df_c["id_student"]))
    gss2 = GroupShuffleSplit(n_splits=1, test_size=0.1765, random_state=seed)
    sub_tr, sub_va = next(gss2.split(df_c.iloc[idx_trva], df_c.iloc[idx_trva]["y_at_risk"], groups=df_c.iloc[idx_trva]["id_student"]))
    idx_tr, idx_va = idx_trva[sub_tr], idx_trva[sub_va]

    pre = ColumnTransformer([
        ("cat", Pipeline([("imp", SimpleImputer(strategy="most_frequent")), ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), cat_cols),
        ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
    ])
    df_tr, df_va, df_te = df_c.iloc[idx_tr], df_c.iloc[idx_va], df_c.iloc[idx_te]
    y_tr, y_va, y_te = df_tr["y_at_risk"].values, df_va["y_at_risk"].values, df_te["y_at_risk"].values

    X_tr = pre.fit_transform(df_tr)
    X_va = pre.transform(df_va)
    X_te = pre.transform(df_te)

    seq_tr = seq_c[idx_tr].copy()
    seq_va = seq_c[idx_va].copy()
    seq_te = seq_c[idx_te].copy()
    sm = seq_tr.mean(axis=(0, 1), keepdims=True)
    ss = seq_tr.std(axis=(0, 1), keepdims=True) + 1e-6
    seq_tr = (seq_tr - sm) / ss
    seq_va = (seq_va - sm) / ss
    seq_te = (seq_te - sm) / ss

    rows = []

    # 1. Omarbekova et al. (2026) Adapted: Dual-Stream 2x64 BiLSTM-Attention + Static MLP Fusion
    t0 = time.time()
    omar = _build_omarbekova2026_dual_stream(seq_tr.shape[1], seq_tr.shape[2], X_tr.shape[1], seed=seed)
    omar.fit(
        [seq_tr, X_tr], y_tr,
        validation_data=([seq_va, X_va], y_va),
        epochs=epochs, batch_size=256,
        callbacks=[EarlyStopping(monitor="val_loss", patience=3, restore_best_weights=True)],
        verbose=0,
    )
    prob_omar = omar.predict([seq_te, X_te], verbose=0).ravel()
    met_omar = _cls_metrics_oulad(y_te, prob_omar)
    rows.append({
        "Dataset": "OULAD (UCI #349, Week 8 Causal Holdout)",
        "Method": "Omarbekova et al. (2026) Adapted [Dual-Stream BiLSTM-Attn + MLP]",
        "DOI_or_Source": "10.3389/frai.2026.1811886",
        "N_Train": len(y_tr), "N_Test": len(y_te),
        "MAE": None, "RMSE": None, "R2": None, "TolAcc_050": None, "TolAcc_100": None,
        "AtRisk_F1": met_omar["AtRisk_F1"], "ROC_AUC": met_omar["ROC_AUC"], "Brier": met_omar["Brier"],
        "Accuracy": met_omar["Accuracy"], "Balanced_Acc": met_omar["Balanced_Acc"],
        "PR_AUC": met_omar["PR_AUC"], "ECE": met_omar["ECE"],
        "Adaptation_Notes": "Weekly temporal stream (<= Day 56) + static tabular MLP fusion; single seed holdout.",
        "Duration_Sec": round(time.time() - t0, 2),
    })

    # 2. Wu et al. (2026) Adapted: HGB + Platt Calibration on OULAD Week 8
    t0 = time.time()
    hgb = HistGradientBoostingClassifier(max_iter=220, max_depth=6, learning_rate=0.05, l2_regularization=1.0, random_state=seed)
    hgb.fit(X_tr, y_tr)
    raw_va = np.clip(hgb.predict_proba(X_va)[:, 1], 1e-6, 1.0 - 1e-6)
    raw_te = np.clip(hgb.predict_proba(X_te)[:, 1], 1e-6, 1.0 - 1e-6)
    platt = LogisticRegression(C=10.0).fit(np.log(raw_va / (1.0 - raw_va)).reshape(-1, 1), y_va)
    prob_wu = platt.predict_proba(np.log(raw_te / (1.0 - raw_te)).reshape(-1, 1))[:, 1]
    met_wu = _cls_metrics_oulad(y_te, prob_wu)
    rows.append({
        "Dataset": "OULAD (UCI #349, Week 8 Causal Holdout)",
        "Method": "Wu et al. (2026) Adapted [HGB + Platt Calibration]",
        "DOI_or_Source": "10.1371/journal.pone.0352867",
        "N_Train": len(y_tr), "N_Test": len(y_te),
        "MAE": None, "RMSE": None, "R2": None, "TolAcc_050": None, "TolAcc_100": None,
        "AtRisk_F1": met_wu["AtRisk_F1"], "ROC_AUC": met_wu["ROC_AUC"], "Brier": met_wu["Brier"],
        "Accuracy": met_wu["Accuracy"], "Balanced_Acc": met_wu["Balanced_Acc"],
        "PR_AUC": met_wu["PR_AUC"], "ECE": met_wu["ECE"],
        "Adaptation_Notes": "HGB classifier + validation Platt calibration on <= Day 56 causal features.",
        "Duration_Sec": round(time.time() - t0, 2),
    })

    # Reference rows from external_validation_comparison.csv if already computed
    ext_csv = os.path.join(root, "research_outputs", "tables", "external_validation_comparison.csv")
    if os.path.exists(ext_csv):
        df_ext = pd.read_csv(ext_csv)
        sub = df_ext[(df_ext["Cutoff_Week"] == cutoff_weeks) & (df_ext["Split_Protocol"].str.contains("Student-Disjoint"))]
        for mref, label in [
            ("Fixed_Stacking_5", "SAPFS Fixed Logistic Stacking-5 (Ref)"),
            ("HAUS_SAPFS_Adaptive", "HAUS-SAPFS Adaptive Gating (Proposed)"),
        ]:
            hit = sub[sub["Model"] == mref]
            if len(hit):
                r = hit.iloc[0]
                rows.append({
                    "Dataset": "OULAD (UCI #349, Week 8 Causal Holdout)",
                    "Method": label,
                    "DOI_or_Source": "This Work (SAPFS Phase II)",
                    "N_Train": int(r["N_Train"]), "N_Test": int(r["N_Test"]),
                    "MAE": None, "RMSE": None, "R2": None, "TolAcc_050": None, "TolAcc_100": None,
                    "AtRisk_F1": float(r["AtRisk_F1"]), "ROC_AUC": float(r["ROC_AUC"]), "Brier": float(r["Brier"]),
                    "Accuracy": float(r["Accuracy"]), "Balanced_Acc": float(r["Balanced_Acc"]),
                    "PR_AUC": float(r["PR_AUC"]), "ECE": float(r["ECE"]),
                    "Adaptation_Notes": "Identical Week-8 Student-Disjoint split from run_oulad_validation.py.",
                    "Duration_Sec": None,
                })

    # Selective prediction / uncertainty abstention curve on Omarbekova vs Wu vs confidence
    abstain_rows = []
    for label, probs in [("Omarbekova_2026_Adapted", prob_omar), ("Wu_2026_Calibrated_HGB", prob_wu)]:
        conf = np.abs(probs - 0.50) * 2.0
        for cov_target in [1.0, 0.90, 0.80, 0.70]:
            thr_c = np.quantile(conf, 1.0 - cov_target) if cov_target < 1.0 else -1.0
            mk = conf >= thr_c
            abstain_rows.append({
                "Method": label,
                "Target_Coverage": cov_target,
                "Actual_Coverage": round(float(np.mean(mk)), 4),
                "N_Retained": int(np.sum(mk)),
                "Selective_Accuracy": round(float(accuracy_score(y_te[mk], (probs[mk] >= 0.5).astype(int))), 4),
                "Selective_AtRisk_F1": round(float(f1_score(y_te[mk], (probs[mk] >= 0.5).astype(int), zero_division=0)), 4),
                "Selective_ROC_AUC": round(float(roc_auc_score(y_te[mk], probs[mk])), 4),
            })
    return rows, abstain_rows


def main():
    t_start = time.time()
    ml_dir = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(ml_dir, ".."))
    tables_dir = os.path.join(root, "research_outputs", "tables")
    logs_dir = os.path.join(root, "research_outputs", "logs")
    os.makedirs(tables_dir, exist_ok=True)
    os.makedirs(logs_dir, exist_ok=True)

    sapfs_rows = run_sapfs_sota_reproduction(root=root, seed=42)
    oulad_rows, abstain_rows = run_oulad_sota_reproduction(root=root, cutoff_weeks=8, seed=42, epochs=12)

    all_rows = sapfs_rows + oulad_rows
    out_csv = os.path.join(tables_dir, "reproduced_sota_comparison.csv")
    pd.DataFrame(all_rows).to_csv(out_csv, index=False)

    with open(os.path.join(logs_dir, "reproduced_sota_summary.json"), "w") as f:
        json.dump({
            "duration_sec": round(time.time() - t_start, 2),
            "reproduced_rows": all_rows,
            "selective_abstention_sota": abstain_rows,
        }, f, indent=2)

    print(f"REPRODUCED SOTA COMPARISON COMPLETED IN {round(time.time() - t_start, 2)}s -> {out_csv}")


if __name__ == "__main__":
    main()
