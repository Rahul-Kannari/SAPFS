"""
Automated CI-Safe & Local Reproducibility Tests for Evaluation Diagnostics API,
Privacy Allowlist, MAPE Policy, ROC Consistency, JSON/CSV Fallbacks & RBAC.
"""
import json
import os
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
BACKEND_DIR = os.path.join(ROOT, "backend")
ML_DIR = os.path.join(ROOT, "ml_service")
for p in (BACKEND_DIR, ML_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.main import app
from app.core.dependencies import get_current_user
from app.models.models import UserRole
from generate_evaluation_diagnostics import (
    MAPE_POLICY,
    PERMITTED_SCATTER_KEYS,
    ROC_METHOD,
    SAMPLING_METHOD,
    _sha256_file,
    build_evaluation_diagnostics_from_csv,
    compute_masked_mape,
    sanitize_diagnostics_payload,
    unavailable_diagnostics_response,
)

LOCAL_PRED_CSV = os.path.join(ROOT, "research_outputs", "predictions", "test_predictions.csv")
COMMITTED_DIAG_JSON = os.path.join(ML_DIR, "models", "evaluation_diagnostics_v3.json")
COMMITTED_V3_JSON = os.path.join(ML_DIR, "models", "evaluation_results_v3.json")


class _DummyUser:
    def __init__(self, role: UserRole):
        self.id = "00000000-0000-0000-0000-000000000001"
        self.role = role
        self.is_active = True


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _assert_unavailable_schema(payload: dict):
    assert payload["available"] is False
    assert isinstance(payload.get("reason"), str) and len(payload["reason"]) > 0
    assert payload["n_test_samples"] == 0
    assert payload["n_scatter_sampled"] == 0
    assert payload["roc_meta"] == {}
    assert payload["roc_series"] == {}
    assert payload["roc_skipped"] == {}
    assert payload["actual_vs_predicted"] == []
    assert payload["regression_summary"] == {}
    assert payload["provenance"] == {}


def test_diagnostics_allowlist_strips_identifiers_across_all_records(tmp_path):
    csv_path = tmp_path / "privacy_preds.csv"
    pd.DataFrame({
        "student_id": [101, 102, 103, 104, 105],
        "semester": [1, 2, 3, 4, 5],
        "email": ["a@x.edu", "b@x.edu", "c@x.edu", "d@x.edu", "e@x.edu"],
        "custom_note": ["p1", "p2", "p3", "p4", "p5"],
        "y_true_next_sgpa": [5.0, 6.5, 7.2, 8.4, 9.1],
        "y_true_at_risk": [1, 0, 0, 0, 0],
        "pred_persistence": [5.2, 6.2, 7.0, 8.1, 8.9],
        "pred_catboost": [5.1, 6.4, 7.3, 8.2, 9.0],
        "pred_bilstm_attention": [5.4, 6.3, 7.1, 8.0, 8.8],
        "pred_stacking_5": [5.15, 6.45, 7.25, 8.3, 9.05],
        "pred_haus_full": [5.1, 6.42, 7.22, 8.32, 9.02],
        "calibrated_risk_prob_iso": [0.85, 0.20, 0.10, 0.05, 0.02],
    }).to_csv(csv_path, index=False)

    res = build_evaluation_diagnostics_from_csv(str(csv_path), scatter_target_points=5)
    assert res["available"] is True
    assert res["n_test_samples"] == 5
    assert len(res["actual_vs_predicted"]) == 5
    for row in res["actual_vs_predicted"]:
        assert set(row.keys()).issubset(PERMITTED_SCATTER_KEYS)
        assert "actual" in row and "stacking_5" in row


def test_sanitize_payload_validates_structure_and_allowlist():
    dirty = {
        "available": True,
        "n_test_samples": 1,
        "roc_meta": {},
        "roc_series": {},
        "regression_summary": {},
        "actual_vs_predicted": [
            {"student_id": 99, "semester": 3, "secret": "xyz", "actual": 7.5, "stacking_5": 7.4}
        ],
    }
    clean = sanitize_diagnostics_payload(dirty)
    assert clean["actual_vs_predicted"] == [{"actual": 7.5, "stacking_5": 7.4}]

    malformed = sanitize_diagnostics_payload({"available": True, "roc_meta": "bad"})
    _assert_unavailable_schema(malformed)


def test_mape_excludes_zeros_and_allows_above_100_percent():
    # Errors: 0.0 excluded; 2.0 -> |6-2|/2 = 200%; 10.0 -> |9-10|/10 = 10% => mean = 105.0%
    mape_val, n_zero = compute_masked_mape(np.array([0.0, 2.0, 10.0]), np.array([2.0, 6.0, 9.0]))
    assert n_zero == 1
    assert mape_val == pytest.approx(105.0, abs=1e-4)

    mape_none, n_zero_all = compute_masked_mape(np.array([0.0, np.nan]), np.array([1.0, 2.0]))
    assert mape_none is None
    assert n_zero_all == 1


def test_roc_validates_binary_labels_filters_inf_and_skips_bad_columns(tmp_path):
    csv_path = tmp_path / "roc_edge.csv"
    pd.DataFrame({
        "y_true_next_sgpa": [4.5, 5.5, 7.5, 8.5, 9.0],
        "y_true_at_risk": [1, 1, 0, 0, 0],
        "pred_stacking_5": [4.8, np.inf, 7.6, -np.inf, 8.7],  # inf must be filtered BEFORE clipping
        "pred_catboost": [4.9, 5.2, np.nan, 8.1, 8.8],
    }).to_csv(csv_path, index=False)

    res = build_evaluation_diagnostics_from_csv(str(csv_path))
    assert res["available"] is True
    assert res["roc_meta"]["stacking_5"]["n_valid"] == 3  # 2 inf rows filtered out
    assert "missing column" in res["roc_skipped"]["persistence_baseline"]

    # Non-binary labels (e.g., 0.5 / 2) must be rejected cleanly before int casting
    non_bin_csv = tmp_path / "non_binary.csv"
    pd.DataFrame({
        "y_true_next_sgpa": [5.0, 6.0, 7.0],
        "y_true_at_risk": [0, 0.5, 2],
        "pred_stacking_5": [5.1, 6.1, 7.1],
    }).to_csv(non_bin_csv, index=False)
    res_nb = build_evaluation_diagnostics_from_csv(str(non_bin_csv))
    assert "non-binary" in res_nb["roc_skipped"]["stacking_5"]


def test_empty_malformed_and_unreadable_csv_handling(tmp_path):
    _assert_unavailable_schema(build_evaluation_diagnostics_from_csv(str(tmp_path / "missing.csv")))

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("")
    _assert_unavailable_schema(build_evaluation_diagnostics_from_csv(str(empty_csv)))

    bad_cols_csv = tmp_path / "bad_cols.csv"
    pd.DataFrame({"foo": [1, 2]}).to_csv(bad_cols_csv, index=False)
    _assert_unavailable_schema(build_evaluation_diagnostics_from_csv(str(bad_cols_csv)))

    # Binary invalid UTF-8 bytes
    bin_csv = tmp_path / "corrupt.csv"
    bin_csv.write_bytes(b"\xff\xfe\x00\x00not-a-csv")
    _assert_unavailable_schema(build_evaluation_diagnostics_from_csv(str(bin_csv)))


def test_synthetic_csv_reproducibility_ci_always_runs(tmp_path):
    rng = np.random.RandomState(42)
    n = 40
    y_true = np.round(np.linspace(3.5, 9.5, n), 2)
    df_syn = pd.DataFrame({
        "student_id": np.arange(1000, 1000 + n),
        "semester": (np.arange(n) % 6) + 1,
        "y_true_next_sgpa": y_true,
        "y_true_at_risk": (y_true < 6.0).astype(int),
        "pred_persistence": np.clip(y_true + rng.normal(0, 0.4, n), 0, 10),
        "pred_catboost": np.clip(y_true + rng.normal(0, 0.3, n), 0, 10),
        "pred_bilstm_attention": np.clip(y_true + rng.normal(0, 0.35, n), 0, 10),
        "pred_stacking_5": np.clip(y_true + rng.normal(0, 0.25, n), 0, 10),
        "pred_haus_full": np.clip(y_true + rng.normal(0, 0.24, n), 0, 10),
        "calibrated_risk_prob_iso": np.clip((6.5 - y_true) / 4.0 + 0.5, 0.01, 0.99),
    })
    syn_csv = tmp_path / "synthetic_preds.csv"
    df_syn.to_csv(syn_csv, index=False)

    run1 = build_evaluation_diagnostics_from_csv(str(syn_csv), seed=42, scatter_target_points=15)
    run2 = build_evaluation_diagnostics_from_csv(str(syn_csv), seed=42, scatter_target_points=15)

    assert run1["available"] is True
    for k in ("n_test_samples", "n_scatter_sampled", "regression_summary", "roc_meta", "roc_series", "actual_vs_predicted"):
        assert run1[k] == run2[k]
    assert run1["provenance"]["source_sha256"] == run2["provenance"]["source_sha256"] == _sha256_file(str(syn_csv))


def test_committed_diagnostics_json_schema_and_privacy_every_record():
    assert os.path.exists(COMMITTED_DIAG_JSON)
    diag = json.load(open(COMMITTED_DIAG_JSON))
    assert diag["available"] is True
    assert isinstance(diag["n_test_samples"], int) and diag["n_test_samples"] > 0
    assert diag["n_scatter_sampled"] == len(diag["actual_vs_predicted"])
    assert diag["provenance"]["sampling_method"] == SAMPLING_METHOD
    assert diag["provenance"]["mape_policy"] == MAPE_POLICY
    assert diag["provenance"]["roc_method"] == ROC_METHOD
    for row in diag["actual_vs_predicted"]:
        assert set(row.keys()).issubset(PERMITTED_SCATTER_KEYS)
        assert "actual" in row


def test_real_rbac_authorization_without_overriding_role_dependency(client):
    # 1. Unauthenticated rejected
    r_unauth = client.get("/api/v2/agents/evaluation/diagnostics")
    assert r_unauth.status_code in (401, 403)

    # 2. Override ONLY get_current_user so require_faculty_or_admin executes its actual role guard
    app.dependency_overrides[get_current_user] = lambda: _DummyUser(UserRole.student)
    r_student = client.get("/api/v2/agents/evaluation/diagnostics")
    assert r_student.status_code == 403

    for allowed_role in (UserRole.faculty, UserRole.admin):
        app.dependency_overrides[get_current_user] = lambda r=allowed_role: _DummyUser(r)
        resp = client.get("/api/v2/agents/evaluation/diagnostics")
        assert resp.status_code == 200
        body = resp.json()
        assert body["available"] is True
        for row in body["actual_vs_predicted"]:
            assert set(row.keys()).issubset(PERMITTED_SCATTER_KEYS)


def test_invalid_json_falls_back_cleanly_to_csv_or_unavailable(client, monkeypatch, tmp_path):
    import app.api.v2.endpoints.agents as agents_mod

    bad_ml = tmp_path / "ml_service"
    (bad_ml / "models").mkdir(parents=True)
    # Write malformed JSON
    (bad_ml / "models" / "evaluation_diagnostics_v3.json").write_text("{corrupt-json")
    # Write valid fallback generator stub using missing CSV dir so unavailable schema returns cleanly
    monkeypatch.setattr(agents_mod, "_resolve_ml_service_dir", lambda: str(bad_ml))
    # Also ensure /app/ml_models doesn't mask it
    orig_exists = os.path.exists
    monkeypatch.setattr(os.path, "exists", lambda p: False if str(p).startswith("/app/ml_models") else orig_exists(p))

    app.dependency_overrides[get_current_user] = lambda: _DummyUser(UserRole.admin)
    resp = client.get("/api/v2/agents/evaluation/diagnostics")
    assert resp.status_code == 200
    _assert_unavailable_schema(resp.json())

    # Now provide valid schema-violating JSON (e.g. non-dict regression_summary) + fallback valid CSV
    (bad_ml / "models" / "evaluation_diagnostics_v3.json").write_text(json.dumps({"available": True, "roc_meta": "bad"}))
    preds_dir = tmp_path / "research_outputs" / "predictions"
    preds_dir.mkdir(parents=True)
    pd.DataFrame({
        "student_id": [1, 2, 3],
        "y_true_next_sgpa": [4.0, 7.0, 8.5],
        "y_true_at_risk": [1, 0, 0],
        "pred_stacking_5": [4.2, 6.8, 8.4],
    }).to_csv(preds_dir / "test_predictions.csv", index=False)
    # Copy generator into tmp ml_service
    with open(os.path.join(ML_DIR, "generate_evaluation_diagnostics.py"), "r") as src_f:
        (bad_ml / "generate_evaluation_diagnostics.py").write_text(src_f.read())
    with open(os.path.join(ML_DIR, "diagnostics_validator.py"), "r") as src_v:
        (bad_ml / "diagnostics_validator.py").write_text(src_v.read())

    # Inject bad_ml cleanly for fallback import
    sys.path.insert(0, str(bad_ml))
    try:
        resp2 = client.get("/api/v2/agents/evaluation/diagnostics")
        assert resp2.status_code == 200
        b2 = resp2.json()
        assert b2["available"] is True
        assert b2["n_test_samples"] == 3
        for row in b2["actual_vs_predicted"]:
            assert set(row.keys()).issubset(PERMITTED_SCATTER_KEYS)
    finally:
        if str(bad_ml) in sys.path:
            sys.path.remove(str(bad_ml))


@pytest.mark.skipif(
    not os.path.exists(LOCAL_PRED_CSV),
    reason="Local research_outputs/predictions/test_predictions.csv is excluded from GitHub via .gitignore.",
)
def test_reproducibility_json_matches_local_test_predictions_and_v3():
    diag = json.load(open(COMMITTED_DIAG_JSON))
    rebuilt = build_evaluation_diagnostics_from_csv(
        LOCAL_PRED_CSV,
        seed=42,
        source_label="research_outputs/predictions/test_predictions.csv",
    )

    for det_key in (
        "n_test_samples",
        "n_scatter_sampled",
        "regression_summary",
        "roc_meta",
        "roc_series",
        "roc_skipped",
        "actual_vs_predicted",
    ):
        assert diag[det_key] == rebuilt[det_key], f"Mismatch on deterministic field '{det_key}'"

    # Deterministic provenance fields (excluding timestamp/environment-dependent fields)
    assert diag["provenance"]["source_sha256"] == rebuilt["provenance"]["source_sha256"] == _sha256_file(LOCAL_PRED_CSV)
    assert diag["provenance"]["seed"] == rebuilt["provenance"]["seed"] == 42
    assert diag["provenance"]["sampling_method"] == rebuilt["provenance"]["sampling_method"]
    assert diag["provenance"]["mape_policy"] == rebuilt["provenance"]["mape_policy"]
    assert diag["provenance"]["roc_method"] == rebuilt["provenance"]["roc_method"]

    # Cross-check against evaluation_results_v3.json for matching models & compatible definitions
    ev3 = json.load(open(COMMITTED_V3_JSON))
    common_reg = (
        "persistence_baseline",
        "ridge_regression",
        "xgboost",
        "lightgbm",
        "catboost",
        "random_forest",
        "bilstm_attention",
        "stacking_4",
        "stacking_5",
    )
    for mk in common_reg:
        assert diag["regression_summary"][mk]["mae"] == ev3["models"][mk]["mae"]
        assert diag["regression_summary"][mk]["rmse"] == ev3["models"][mk]["rmse"]
        assert diag["regression_summary"][mk]["r2"] == ev3["models"][mk]["r2"]
        assert diag["regression_summary"][mk]["mape"] == ev3["models"][mk]["mape"]

    # ROC-AUC agrees exactly for inverse-SGPA models, whereas stacking_5 differs intentionally:
    # diagnostics uses 1 - pred_stacking_5/10 (0.9162) vs evaluation_results_v3 classifier probability (0.9153).
    for mk in ("persistence_baseline", "catboost", "bilstm_attention"):
        assert diag["roc_meta"][mk]["auc"] == ev3["models"][mk]["roc_auc"]
    assert diag["roc_meta"]["stacking_5"]["auc"] == 0.9162
    assert ev3["models"]["stacking_5"]["roc_auc"] == 0.9153

    # Independently recompute regression & ROC-AUC directly from raw held-out CSV via sklearn/numpy
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, roc_auc_score
    df_csv = pd.read_csv(LOCAL_PRED_CSV)
    yt = df_csv["y_true_next_sgpa"].values.astype(float)
    yb = df_csv["y_true_at_risk"].values.astype(int)
    assert len(yt) == 2107
    assert diag["provenance"]["source_sha256"] == "5cafa53b465e9c866d19390eddd3e178a6c195c907e8c76b5c4b8f5d638ed890"
    assert diag["n_scatter_sampled"] == 352
    assert len(diag["regression_summary"]) == 10
    assert len(diag["roc_meta"]) == 5

    for mk, col in (
        ("stacking_5", "pred_stacking_5"),
        ("haus_full", "pred_haus_full"),
        ("catboost", "pred_catboost"),
    ):
        yp = df_csv[col].values.astype(float)
        assert round(float(mean_absolute_error(yt, yp)), 4) == diag["regression_summary"][mk]["mae"]
        assert round(float(np.sqrt(mean_squared_error(yt, yp))), 4) == diag["regression_summary"][mk]["rmse"]
        assert round(float(r2_score(yt, yp)), 4) == diag["regression_summary"][mk]["r2"]
        mape_rec, _ = compute_masked_mape(yt, yp)
        assert mape_rec == diag["regression_summary"][mk]["mape"]
        assert round(float(np.mean(np.abs(yt - yp) <= 0.50) * 100.0), 2) == diag["regression_summary"][mk]["tol_050"]
        assert round(float(np.mean(np.abs(yt - yp) <= 1.00) * 100.0), 2) == diag["regression_summary"][mk]["tol_100"]

    assert round(float(roc_auc_score(yb, np.clip(1.0 - df_csv["pred_stacking_5"].values / 10.0, 0.0, 1.0))), 4) == 0.9162
    assert round(float(roc_auc_score(yb, np.clip(df_csv["calibrated_risk_prob_iso"].values, 0.0, 1.0))), 4) == 0.9152


def _valid_base_payload():
    return {
        "available": True,
        "n_test_samples": 4,
        "n_scatter_sampled": 2,
        "roc_meta": {
            "stacking_5": {
                "label": "5-Model Hybrid Stack",
                "auc": 0.9,
                "color": "#3b82f6",
                "n_valid": 4,
                "n_vertices": 3,
            }
        },
        "roc_series": {
            "stacking_5": [
                {"fpr": 0.0, "tpr": 0.0},
                {"fpr": 0.25, "tpr": 0.75},
                {"fpr": 1.0, "tpr": 1.0},
            ]
        },
        "roc_skipped": {},
        "actual_vs_predicted": [
            {"actual": 5.5, "stacking_5": 5.7},
            {"actual": 8.2, "stacking_5": 8.0},
        ],
        "regression_summary": {
            "stacking_5": {
                "label": "5-Model Hybrid Stack",
                "n_valid": 4,
                "mae": 0.25,
                "rmse": 0.30,
                "r2": 0.85,
                "mape": 4.2,
                "tol_050": 75.0,
                "tol_100": 100.0,
            }
        },
        "provenance": {"seed": 42, "source_dataset": "synthetic_fixture.csv"},
    }


def test_strict_validator_rejects_malformed_roc_numeric_and_count_edge_cases():
    # 1. Invalid nested ROC metadata & key mismatch
    p_mismatch = _valid_base_payload()
    p_mismatch["roc_series"] = {}
    _assert_unavailable_schema(sanitize_diagnostics_payload(p_mismatch))

    p_bad_nvert = _valid_base_payload()
    p_bad_nvert["roc_meta"]["stacking_5"]["n_vertices"] = 1  # < len(pts)=3
    _assert_unavailable_schema(sanitize_diagnostics_payload(p_bad_nvert))

    p_both_plot_skip = _valid_base_payload()
    p_both_plot_skip["roc_skipped"] = {"stacking_5": "cannot be both"}
    _assert_unavailable_schema(sanitize_diagnostics_payload(p_both_plot_skip))

    # 2. Out-of-range ROC coordinates & AUC
    for bad_coord in (-0.01, 1.01, float("nan"), float("inf"), True, "0.5"):
        p_coord = _valid_base_payload()
        p_coord["roc_series"]["stacking_5"][1]["tpr"] = bad_coord
        _assert_unavailable_schema(sanitize_diagnostics_payload(p_coord))

    for bad_auc in (-0.1, 1.2, float("nan"), float("inf"), False, "0.9"):
        p_auc = _valid_base_payload()
        p_auc["roc_meta"]["stacking_5"]["auc"] = bad_auc
        _assert_unavailable_schema(sanitize_diagnostics_payload(p_auc))

    # 3. NaN, Inf, strings, and booleans in counts & regression metrics
    for bad_cnt in (True, False, "4", -1, 2.5):
        p_cnt = _valid_base_payload()
        p_cnt["n_test_samples"] = bad_cnt
        _assert_unavailable_schema(sanitize_diagnostics_payload(p_cnt))

    for bad_mae in (None, -0.5, float("nan"), float("inf"), True, "0.2"):
        p_mae = _valid_base_payload()
        p_mae["regression_summary"]["stacking_5"]["mae"] = bad_mae
        _assert_unavailable_schema(sanitize_diagnostics_payload(p_mae))

    p_null_rmse = _valid_base_payload()
    del p_null_rmse["regression_summary"]["stacking_5"]["rmse"]
    _assert_unavailable_schema(sanitize_diagnostics_payload(p_null_rmse))

    # 4. Inconsistent sample counts (n_scatter_sampled != len, or n_valid > n_test_samples)
    p_incons = _valid_base_payload()
    p_incons["n_scatter_sampled"] = 99
    _assert_unavailable_schema(sanitize_diagnostics_payload(p_incons))

    p_nvalid = _valid_base_payload()
    p_nvalid["regression_summary"]["stacking_5"]["n_valid"] = 10
    _assert_unavailable_schema(sanitize_diagnostics_payload(p_nvalid))


def test_strict_validator_preserves_valid_edge_cases_and_strips_nested_pii():
    payload = _valid_base_payload()
    # Valid negative R2, valid MAPE > 100%, nullable R2/MAPE on another model, missing scatter prediction for one model
    payload["regression_summary"]["stacking_5"]["r2"] = -0.3421
    payload["regression_summary"]["stacking_5"]["mape"] = 148.75
    payload["regression_summary"]["ridge_regression"] = {
        "label": "Ridge Regression",
        "n_valid": 4,
        "mae": 0.4,
        "rmse": 0.5,
        "r2": None,
        "mape": None,
        "tol_050": 60.0,
        "tol_100": 90.0,
        "email": "leak@nested.edu",
    }
    payload["actual_vs_predicted"][1] = {"actual": 8.2, "student_id": "LEAK"}  # stacking_5 omitted here intentionally
    payload["top_secret_students"] = [{"name": "Alice"}]
    payload["provenance"]["student_emails"] = ["a@b.edu"]

    clean = sanitize_diagnostics_payload(payload)
    assert clean["available"] is True
    assert clean["regression_summary"]["stacking_5"]["r2"] == -0.3421
    assert clean["regression_summary"]["stacking_5"]["mape"] == 148.75
    assert clean["regression_summary"]["ridge_regression"]["r2"] is None
    assert clean["regression_summary"]["ridge_regression"]["mape"] is None
    assert "email" not in clean["regression_summary"]["ridge_regression"]
    assert "top_secret_students" not in clean
    assert "student_emails" not in clean["provenance"]
    assert clean["actual_vs_predicted"][1] == {"actual": 8.2}  # missing model prediction omitted, NOT converted to 0


def test_evaluation_dashboard_frontend_has_no_hardcoded_provenance_and_safe_formatting():
    src = (
        Path(__file__).resolve().parents[2]
        / "frontend"
        / "src"
        / "pages"
        / "advanced"
        / "EvaluationDashboard.jsx"
    ).read_text(encoding="utf-8")
    assert "2,107 held-out transitions across 301" not in src
    assert "Stacking-5 R²=0.6954" not in src
    assert "Platt Brier 0.0934" not in src
    assert "toFiniteNum" in src
    assert "fmtNum" in src
    assert "scatterPairs" in src
    assert "downsampled and rounded empirical vertices" in src
