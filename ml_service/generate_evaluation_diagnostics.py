"""
Reproducible Evaluation Diagnostics Generator (Phase II / Audit-Ready, Python 3.11+ Compatible)

Generates privacy-preserving evaluation diagnostics JSON (`evaluation_diagnostics_v3.json`)
directly from held-out prediction CSVs (`research_outputs/predictions/test_predictions.csv`):
  1. Explicit field allowlist for scatter outputs (`actual` and known model predictions only; strips
     student_id, semester, and any unpermitted attributes).
  2. Computes exact paired regression summary metrics (MAE, RMSE, R2, MAPE, Tol +/-0.50, Tol +/-1.00)
     with explicit zero-actual exclusion for MAPE (percentage scale >= 0%, unbounded above 100%).
  3. Filters non-finite scores before clipping, validates strictly binary {0, 1} ROC labels before
     integer casting, and passes identical sanitized score arrays to both `roc_curve` and
     `roc_auc_score` without grid interpolation. AUC is computed over full valid score arrays while
     displayed ROC vertices are uniformly downsampled and rounded to 4 decimal places.
  4. Samples Actual vs. Predicted scatter points via deterministic sorted-stride sampling (ascending y_true).
  5. Records full provenance metadata and handles missing/empty/malformed/unreadable CSVs safely.
"""
import argparse
import datetime
import hashlib
import json
import os
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    roc_auc_score,
    roc_curve,
)

from diagnostics_validator import (
    MODEL_COLS,
    PERMITTED_SCATTER_KEYS,
    unavailable_diagnostics_response,
    validate_and_sanitize_diagnostics as sanitize_diagnostics_payload,
)

MAPE_POLICY = (
    "Percentage scale (>= 0%, unbounded above 100%); computed over finite pairs with "
    "|actual SGPA| > 1e-9 (zero actuals excluded explicitly to avoid division by zero); "
    "returns null/N/A if undefined."
)
SAMPLING_METHOD = "deterministic sorted-stride sampling (ascending y_true_next_sgpa)"
ROC_METHOD = (
    "roc_auc_score is computed on full valid finite score arrays; displayed roc_series vertices "
    "are exact empirical sklearn.metrics.roc_curve(drop_intermediate=True) points uniformly "
    "downsampled (when > max_points) and rounded to 4 decimal places without linear interpolation."
)

ROC_SOURCES: List[Tuple[str, str, str, str, str]] = [
    ("persistence_baseline", "Persistence Baseline", "pred_persistence", "inverse_sgpa", "#64748b"),
    ("catboost", "CatBoost", "pred_catboost", "inverse_sgpa", "#f59e0b"),
    ("bilstm_attention", "BiLSTM+Attn", "pred_bilstm_attention", "inverse_sgpa", "#06b6d4"),
    ("stacking_5", "5-Model Hybrid Stack", "pred_stacking_5", "inverse_sgpa", "#3b82f6"),
    ("haus_full", "HAUS-SAPFS Adaptive", "calibrated_risk_prob_iso", "probability", "#ef4444"),
]


def _sha256_file(path: str) -> Optional[str]:
    if not os.path.exists(path):
        return None
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def compute_masked_mape(y_true: np.ndarray, y_pred: np.ndarray) -> Tuple[Optional[float], int]:
    """
    Compute percentage MAPE (>= 0%, unbounded above 100%) over finite pairs where |actual| > 1e-9.
    Returns (mape_pct_or_None, n_zero_excluded).
    """
    yt = np.asarray(y_true, dtype=float)
    yp = np.asarray(y_pred, dtype=float)
    finite = np.isfinite(yt) & np.isfinite(yp)
    yt_f, yp_f = yt[finite], yp[finite]
    nonzero = np.abs(yt_f) > 1e-9
    n_zeros = int(np.sum(~nonzero))
    if not np.any(nonzero):
        return None, n_zeros
    mape_val = float(np.mean(np.abs(yp_f[nonzero] - yt_f[nonzero]) / np.abs(yt_f[nonzero])) * 100.0)
    return round(mape_val, 2), n_zeros


def _downsample_exact_roc_vertices(fpr: np.ndarray, tpr: np.ndarray, max_points: int = 120) -> List[Dict[str, float]]:
    """Preserve exact empirical (fpr, tpr) vertices without linear interpolation."""
    n = len(fpr)
    if n <= max_points:
        indices = np.arange(n)
    else:
        indices = np.unique(np.round(np.linspace(0, n - 1, max_points)).astype(int))
    return [
        {"fpr": round(float(fpr[i]), 4), "tpr": round(float(tpr[i]), 4)}
        for i in indices
    ]


def build_evaluation_diagnostics_from_csv(
    pred_csv_path: str,
    seed: int = 42,
    scatter_target_points: int = 350,
    max_roc_points: int = 120,
    source_label: Optional[str] = None,
) -> Dict[str, Any]:
    """Build privacy-safe, reproducible diagnostics payload from held-out prediction CSV."""
    if not os.path.exists(pred_csv_path):
        return unavailable_diagnostics_response("Prediction dataset not found.")

    try:
        df = pd.read_csv(pred_csv_path)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError, OSError, ValueError) as exc:
        return unavailable_diagnostics_response(f"Unable to read prediction CSV: {type(exc).__name__}.")

    if df.empty or "y_true_next_sgpa" not in df.columns:
        return unavailable_diagnostics_response("Prediction dataset is empty or missing column y_true_next_sgpa.")

    y_true_raw = pd.to_numeric(df["y_true_next_sgpa"], errors="coerce").values.astype(float)
    valid_target_mask = np.isfinite(y_true_raw)
    if not np.any(valid_target_mask):
        return unavailable_diagnostics_response("No finite ground-truth SGPA observations available.")

    # 1. Exact ROC curves + identical-score full-array ROC-AUC
    roc_meta: Dict[str, Any] = {}
    roc_series: Dict[str, List[Dict[str, float]]] = {}
    roc_skipped: Dict[str, str] = {}

    if "y_true_at_risk" in df.columns:
        y_bin_raw = pd.to_numeric(df["y_true_at_risk"], errors="coerce").values.astype(float)
    else:
        y_bin_raw = np.where(valid_target_mask, (y_true_raw < 6.0).astype(float), np.nan)

    for mkey, label, col, mode, color in ROC_SOURCES:
        if col not in df.columns:
            roc_skipped[mkey] = f"missing column '{col}'"
            continue

        raw_vals = pd.to_numeric(df[col], errors="coerce").values.astype(float)
        # Filter non-finite inputs BEFORE clipping so +inf/-inf are excluded, not clamped
        pair_mask = np.isfinite(y_bin_raw) & np.isfinite(raw_vals)
        if np.sum(pair_mask) < 2:
            roc_skipped[mkey] = "insufficient finite pairs"
            continue

        y_b_float = y_bin_raw[pair_mask]
        if not np.all((y_b_float == 0.0) | (y_b_float == 1.0)):
            roc_skipped[mkey] = "non-binary ground truth labels (expected {0, 1})"
            continue

        y_b = y_b_float.astype(int)
        if len(np.unique(y_b)) < 2:
            roc_skipped[mkey] = "single-class ground truth"
            continue

        vals_v = raw_vals[pair_mask]
        if mode == "inverse_sgpa":
            s_v = np.clip(1.0 - (vals_v / 10.0), 0.0, 1.0)
        else:
            s_v = np.clip(vals_v, 0.0, 1.0)

        fpr, tpr, _ = roc_curve(y_b, s_v, drop_intermediate=True)
        auc_val = float(roc_auc_score(y_b, s_v))
        roc_meta[mkey] = {
            "label": label,
            "auc": round(auc_val, 4),
            "color": color,
            "n_valid": int(len(y_b)),
            "n_vertices": int(len(fpr)),
        }
        roc_series[mkey] = _downsample_exact_roc_vertices(fpr, tpr, max_points=max_roc_points)

    # 2. Regression summary across full cohort per available model column
    regression_summary: Dict[str, Any] = {}
    total_zeros_excluded = 0
    for mkey, (label, col) in MODEL_COLS.items():
        if col not in df.columns:
            continue
        yh_raw = pd.to_numeric(df[col], errors="coerce").values.astype(float)
        pmask = valid_target_mask & np.isfinite(yh_raw)
        if not np.any(pmask):
            continue
        yt_v, yh_v = y_true_raw[pmask], yh_raw[pmask]
        abs_err = np.abs(yt_v - yh_v)
        mse_val = float(mean_squared_error(yt_v, yh_v))
        rmse_val = float(np.sqrt(mse_val))
        r2_val = float(r2_score(yt_v, yh_v)) if len(yt_v) >= 2 and np.std(yt_v) > 0 else None
        mape_val, n_zero = compute_masked_mape(yt_v, yh_v)
        total_zeros_excluded = max(total_zeros_excluded, n_zero)

        regression_summary[mkey] = {
            "label": label,
            "n_valid": int(len(yt_v)),
            "mae": round(float(mean_absolute_error(yt_v, yh_v)), 4),
            "rmse": round(rmse_val, 4),
            "r2": round(r2_val, 4) if r2_val is not None else None,
            "mape": mape_val,
            "tol_050": round(float(np.mean(abs_err <= 0.50) * 100.0), 2),
            "tol_100": round(float(np.mean(abs_err <= 1.00) * 100.0), 2),
        }

    # 3. Deterministic sorted-stride sampling (allowlisted keys only)
    valid_indices = np.where(valid_target_mask)[0]
    order = valid_indices[np.argsort(y_true_raw[valid_indices], kind="mergesort")]
    step = max(1, len(order) // max(1, scatter_target_points))
    sampled_idx = order[::step]
    if len(order) > 0 and sampled_idx[-1] != order[-1]:
        sampled_idx = np.append(sampled_idx, order[-1])

    scatter_rows: List[Dict[str, Any]] = []
    for idx in sampled_idx:
        row_obj: Dict[str, Any] = {"actual": round(float(y_true_raw[idx]), 3)}
        for mkey, (_, col) in MODEL_COLS.items():
            if col in df.columns:
                val = pd.to_numeric(df.iloc[idx][col], errors="coerce")
                if pd.notna(val) and np.isfinite(float(val)):
                    row_obj[mkey] = round(float(val), 3)
        scatter_rows.append(row_obj)

    payload = {
        "available": True,
        "n_test_samples": int(np.sum(valid_target_mask)),
        "n_scatter_sampled": int(len(scatter_rows)),
        "roc_meta": roc_meta,
        "roc_series": roc_series,
        "roc_skipped": roc_skipped,
        "actual_vs_predicted": scatter_rows,
        "regression_summary": regression_summary,
        "provenance": {
            "source_dataset": source_label or os.path.basename(pred_csv_path),
            "source_sha256": _sha256_file(pred_csv_path),
            "seed": seed,
            "sampling_method": SAMPLING_METHOD,
            "mape_policy": MAPE_POLICY,
            "n_zero_actuals_excluded_from_mape": total_zeros_excluded,
            "roc_method": ROC_METHOD,
            "sklearn_version": sklearn.__version__,
            "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        },
    }
    return sanitize_diagnostics_payload(payload)


def main():
    ml_dir = os.path.dirname(os.path.abspath(__file__))
    root = os.path.abspath(os.path.join(ml_dir, ".."))
    default_csv = os.path.join(root, "research_outputs", "predictions", "test_predictions.csv")
    default_out = os.path.join(ml_dir, "models", "evaluation_diagnostics_v3.json")

    parser = argparse.ArgumentParser(description="Generate reproducible SAPFS evaluation diagnostics JSON.")
    parser.add_argument("--input-csv", default=default_csv)
    parser.add_argument("--output-json", default=default_out)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    payload = build_evaluation_diagnostics_from_csv(
        args.input_csv,
        seed=args.seed,
        source_label="research_outputs/predictions/test_predictions.csv"
        if os.path.abspath(args.input_csv) == os.path.abspath(default_csv)
        else os.path.basename(args.input_csv),
    )
    if not payload.get("available"):
        raise RuntimeError(f"Failed to build diagnostics: {payload.get('reason')}")

    os.makedirs(os.path.dirname(args.output_json), exist_ok=True)
    with open(args.output_json, "w") as f:
        json.dump(payload, f, indent=2)

    print(
        f"GENERATED {args.output_json} | n_test={payload['n_test_samples']} "
        f"| n_scatter={payload['n_scatter_sampled']} | roc_models={list(payload['roc_meta'].keys())}"
    )


if __name__ == "__main__":
    main()
