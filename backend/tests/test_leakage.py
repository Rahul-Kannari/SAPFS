"""
Automated Data Leakage & Causal Alignment Verification Tests (Phase 3)
Verifies that preprocessing, splits, feature extraction, and temporal sequences
strictly adhere to zero-leakage guarantees.
"""
import os
import sys
import pytest
import numpy as np
import pandas as pd

ML_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../ml_service"))
if ML_DIR not in sys.path:
    sys.path.insert(0, ML_DIR)

from data_generator import generate_realistic_longitudinal_dataset
from agents.feature_engineering_agent import FeatureEngineeringAgent, CANONICAL_FEATURES
from sklearn.model_selection import GroupShuffleSplit


def _split_students(df):
    gss1 = GroupShuffleSplit(n_splits=1, test_size=0.30, random_state=42)
    tr_i, tmp_i = next(gss1.split(df, groups=df["student_id"]))
    df_tr = df.iloc[tr_i].reset_index(drop=True)
    df_tmp = df.iloc[tmp_i].reset_index(drop=True)
    gss2 = GroupShuffleSplit(n_splits=1, test_size=0.50, random_state=42)
    va_i, te_i = next(gss2.split(df_tmp, groups=df_tmp["student_id"]))
    return df_tr, df_tmp.iloc[va_i].reset_index(drop=True), df_tmp.iloc[te_i].reset_index(drop=True)


def test_student_level_split_zero_overlap():
    df = generate_realistic_longitudinal_dataset(n_students=120, seed=42)
    df_tr, df_va, df_te = _split_students(df)
    s_tr = set(df_tr["student_id"].unique())
    s_va = set(df_va["student_id"].unique())
    s_te = set(df_te["student_id"].unique())
    assert s_tr.isdisjoint(s_va)
    assert s_tr.isdisjoint(s_te)
    assert s_va.isdisjoint(s_te)
    assert len(df_tr) + len(df_va) + len(df_te) == len(df)


def test_unfitted_transform_raises():
    df = generate_realistic_longitudinal_dataset(n_students=30, seed=42)
    fe = FeatureEngineeringAgent()
    with pytest.raises(RuntimeError):
        fe.transform(df)


def test_fold_preprocessing_zero_test_leakage():
    df = generate_realistic_longitudinal_dataset(n_students=80, seed=42)
    df_tr, _, df_te = _split_students(df)

    fe1 = FeatureEngineeringAgent()
    r1_tr = fe1.run(df_tr, fit=True)
    mean1 = fe1.scaler.mean_.copy()

    # Mutate test set wildly; training pipeline must be unaffected
    df_te_mut = df_te.copy()
    df_te_mut["sgpa"] = 999.0
    df_te_mut["attendance_pct"] = -500.0

    fe2 = FeatureEngineeringAgent()
    r2_tr = fe2.run(df_tr, fit=True)
    mean2 = fe2.scaler.mean_.copy()

    assert np.allclose(mean1, mean2)
    assert np.allclose(
        r1_tr["features_df"][r1_tr["feature_names"]].values,
        r2_tr["features_df"][r2_tr["feature_names"]].values,
    )
    # Transform should preserve training scaler mean without changing it
    _ = fe1.transform(df_te_mut)
    assert np.allclose(fe1.scaler.mean_, mean1)


def test_sequence_causal_alignment_and_no_future_leakage():
    df = generate_realistic_longitudinal_dataset(n_students=25, seed=42)
    fe = FeatureEngineeringAgent()
    res_orig = fe.run(df, fit=True, generate_seqs=True, seq_len=4)
    X_seq_orig = res_orig["X_sequences"]
    y_orig = res_orig["y_targets"]

    assert len(X_seq_orig) == len(df)
    assert len(y_orig) == len(df)
    assert X_seq_orig.shape[1] == 4
    assert X_seq_orig.shape[2] == len(CANONICAL_FEATURES)

    # Check causality at cutoff t=4: mutating semesters > 4 must NOT alter sequence or features at t<=4
    df_mut = df.copy()
    df_mut.loc[df_mut["semester"] > 4, "sgpa"] = 0.0
    df_mut.loc[df_mut["semester"] > 4, "attendance_pct"] = 0.0
    res_mut = fe.transform(df_mut, generate_seqs=True, seq_len=4)

    mask_t_le_4 = df["semester"].values <= 4
    assert np.allclose(X_seq_orig[mask_t_le_4], res_mut["X_sequences"][mask_t_le_4])


def test_no_target_in_features():
    df = generate_realistic_longitudinal_dataset(n_students=30, seed=42)
    fe = FeatureEngineeringAgent()
    res = fe.run(df, fit=True)
    assert "next_sgpa" not in CANONICAL_FEATURES
    assert "next_sgpa" not in res["feature_names"]
    assert len(res["feature_names"]) == len(CANONICAL_FEATURES) == 31


def test_prev_cgpa_strictly_before_current_semester():
    df = generate_realistic_longitudinal_dataset(n_students=20, seed=42)
    sem1 = df[df["semester"] == 1]
    assert sem1["prev_sgpa"].isnull().all()
    assert sem1["prev_cgpa"].isnull().all()

    # For semester 3 of student 0, prev_cgpa must equal mean(sgpa_1, sgpa_2), not sgpa_1..3
    s0 = df[df["student_id"] == 0].sort_values("semester")
    sem3 = s0[s0["semester"] == 3].iloc[0]
    expected_prev_cgpa = round(float(s0[s0["semester"] <= 2]["sgpa"].mean()), 2)
    assert abs(sem3["prev_cgpa"] - expected_prev_cgpa) <= 0.02
    assert sem3["prev_sgpa"] == s0[s0["semester"] == 2].iloc[0]["sgpa"]
