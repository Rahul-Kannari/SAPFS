"""Shared lightweight schema validator & sanitizer for evaluation diagnostics JSON.

Uses Python standard library only (`math`, `re`, `typing`) so it works identically in
backend API routes, standalone ML generators, CI runners, and slim Docker containers
without importing numpy/pandas/sklearn during API validation.
"""
import math
import re
from typing import Any, Dict, List, Optional, Tuple

MODEL_COLS: Dict[str, Tuple[str, str]] = {
    "persistence_baseline": ("Persistence Baseline", "pred_persistence"),
    "ridge_regression": ("Ridge Regression", "pred_ridge"),
    "xgboost": ("XGBoost", "pred_xgboost"),
    "lightgbm": ("LightGBM", "pred_lightgbm"),
    "catboost": ("CatBoost", "pred_catboost"),
    "random_forest": ("Random Forest", "pred_random_forest"),
    "bilstm_attention": ("BiLSTM+Attn", "pred_bilstm_attention"),
    "stacking_4": ("4-Model Tree Stack", "pred_stacking_4"),
    "stacking_5": ("5-Model Hybrid Stack", "pred_stacking_5"),
    "haus_full": ("HAUS-SAPFS Adaptive", "pred_haus_full"),
}

PERMITTED_MODEL_KEYS = frozenset(MODEL_COLS.keys())
PERMITTED_SCATTER_KEYS = frozenset({"actual", *PERMITTED_MODEL_KEYS})
PERMITTED_TOP_LEVEL_KEYS = frozenset({
    "available",
    "reason",
    "n_test_samples",
    "n_scatter_sampled",
    "roc_meta",
    "roc_series",
    "roc_skipped",
    "actual_vs_predicted",
    "regression_summary",
    "provenance",
})
PERMITTED_REGRESSION_FIELDS = frozenset({
    "label",
    "n_valid",
    "mae",
    "rmse",
    "r2",
    "mape",
    "tol_050",
    "tol_100",
})
PERMITTED_ROC_META_FIELDS = frozenset({
    "label",
    "auc",
    "color",
    "n_valid",
    "n_vertices",
})
PERMITTED_PROVENANCE_FIELDS = frozenset({
    "source_dataset",
    "source_sha256",
    "seed",
    "sampling_method",
    "mape_policy",
    "n_zero_actuals_excluded_from_mape",
    "roc_method",
    "sklearn_version",
    "generated_utc",
    "n_unique_test_students",
})
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def unavailable_diagnostics_response(reason: str) -> Dict[str, Any]:
    """Return a consistent schema whenever diagnostics are unavailable."""
    return {
        "available": False,
        "reason": reason,
        "n_test_samples": 0,
        "n_scatter_sampled": 0,
        "roc_meta": {},
        "roc_series": {},
        "roc_skipped": {},
        "actual_vs_predicted": [],
        "regression_summary": {},
        "provenance": {},
    }


def _is_nonneg_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val >= 0


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _sanitize_regression_summary(raw_summary: Any, n_test_samples: int) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if not isinstance(raw_summary, dict):
        return None, "Malformed diagnostics JSON: invalid 'regression_summary'."

    clean_summary: Dict[str, Any] = {}
    for mkey, entry in raw_summary.items():
        if mkey not in PERMITTED_MODEL_KEYS:
            return None, f"Malformed diagnostics JSON: unknown regression model '{mkey}'."
        if not isinstance(entry, dict):
            return None, f"Malformed diagnostics JSON: regression_summary['{mkey}'] must be an object."

        label = entry.get("label")
        n_valid = entry.get("n_valid")
        mae = entry.get("mae")
        rmse = entry.get("rmse")
        r2 = entry.get("r2")
        mape = entry.get("mape")
        tol_050 = entry.get("tol_050")
        tol_100 = entry.get("tol_100")

        if not isinstance(label, str) or not label.strip():
            return None, f"Malformed diagnostics JSON: invalid label for regression model '{mkey}'."
        if not _is_nonneg_int(n_valid) or n_valid > n_test_samples:
            return None, f"Malformed diagnostics JSON: invalid n_valid for regression model '{mkey}'."
        if not _is_finite_number(mae) or float(mae) < 0.0:
            return None, f"Malformed diagnostics JSON: invalid MAE for '{mkey}'."
        if not _is_finite_number(rmse) or float(rmse) < 0.0:
            return None, f"Malformed diagnostics JSON: invalid RMSE for '{mkey}'."
        if r2 is not None and not _is_finite_number(r2):
            return None, f"Malformed diagnostics JSON: invalid R2 for '{mkey}'."
        if mape is not None and (not _is_finite_number(mape) or float(mape) < 0.0):
            return None, f"Malformed diagnostics JSON: invalid MAPE for '{mkey}'."
        if not _is_finite_number(tol_050) or not (0.0 <= float(tol_050) <= 100.0):
            return None, f"Malformed diagnostics JSON: invalid tol_050 for '{mkey}'."
        if not _is_finite_number(tol_100) or not (0.0 <= float(tol_100) <= 100.0):
            return None, f"Malformed diagnostics JSON: invalid tol_100 for '{mkey}'."

        clean_summary[mkey] = {
            "label": label,
            "n_valid": int(n_valid),
            "mae": float(mae),
            "rmse": float(rmse),
            "r2": float(r2) if r2 is not None else None,
            "mape": float(mape) if mape is not None else None,
            "tol_050": float(tol_050),
            "tol_100": float(tol_100),
        }
    return clean_summary, None


def _sanitize_roc(
    raw_meta: Any,
    raw_series: Any,
    raw_skipped: Any,
    n_test_samples: int,
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, List[Dict[str, float]]]], Optional[Dict[str, str]], Optional[str]]:
    if not isinstance(raw_meta, dict):
        return None, None, None, "Malformed diagnostics JSON: invalid 'roc_meta'."
    if not isinstance(raw_series, dict):
        return None, None, None, "Malformed diagnostics JSON: invalid 'roc_series'."
    if raw_skipped is None:
        raw_skipped = {}
    if not isinstance(raw_skipped, dict):
        return None, None, None, "Malformed diagnostics JSON: invalid 'roc_skipped'."

    if set(raw_meta.keys()) != set(raw_series.keys()):
        return None, None, None, "Malformed diagnostics JSON: roc_meta and roc_series model keys do not match."

    clean_meta: Dict[str, Any] = {}
    clean_series: Dict[str, List[Dict[str, float]]] = {}
    clean_skipped: Dict[str, str] = {}

    for mkey, meta in raw_meta.items():
        if mkey not in PERMITTED_MODEL_KEYS:
            return None, None, None, f"Malformed diagnostics JSON: unknown ROC model '{mkey}'."
        if not isinstance(meta, dict):
            return None, None, None, f"Malformed diagnostics JSON: roc_meta['{mkey}'] must be an object."

        label = meta.get("label")
        auc = meta.get("auc")
        color = meta.get("color", "#3b82f6")
        n_valid = meta.get("n_valid")
        n_vertices = meta.get("n_vertices")

        if not isinstance(label, str) or not label.strip():
            return None, None, None, f"Malformed diagnostics JSON: invalid ROC label for '{mkey}'."
        if not isinstance(color, str) or not color.strip():
            return None, None, None, f"Malformed diagnostics JSON: invalid ROC color for '{mkey}'."
        if not _is_finite_number(auc) or not (0.0 <= float(auc) <= 1.0):
            return None, None, None, f"Malformed diagnostics JSON: invalid ROC-AUC for '{mkey}'."
        if not _is_nonneg_int(n_valid) or n_valid < 2 or n_valid > n_test_samples:
            return None, None, None, f"Malformed diagnostics JSON: invalid ROC n_valid for '{mkey}'."
        if not _is_nonneg_int(n_vertices) or n_vertices < 2:
            return None, None, None, f"Malformed diagnostics JSON: invalid ROC n_vertices for '{mkey}'."

        pts = raw_series.get(mkey)
        if not isinstance(pts, list) or len(pts) < 2 or len(pts) > n_vertices:
            return None, None, None, f"Malformed diagnostics JSON: invalid ROC curve points for '{mkey}'."

        clean_pts: List[Dict[str, float]] = []
        for pt in pts:
            if not isinstance(pt, dict):
                return None, None, None, f"Malformed diagnostics JSON: non-object ROC point for '{mkey}'."
            fpr = pt.get("fpr")
            tpr = pt.get("tpr")
            if not _is_finite_number(fpr) or not _is_finite_number(tpr):
                return None, None, None, f"Malformed diagnostics JSON: non-finite ROC coordinates for '{mkey}'."
            fpr_f, tpr_f = float(fpr), float(tpr)
            if not (0.0 <= fpr_f <= 1.0) or not (0.0 <= tpr_f <= 1.0):
                return None, None, None, f"Malformed diagnostics JSON: out-of-range ROC coordinates for '{mkey}'."
            clean_pts.append({"fpr": fpr_f, "tpr": tpr_f})

        clean_meta[mkey] = {
            "label": label,
            "auc": float(auc),
            "color": color,
            "n_valid": int(n_valid),
            "n_vertices": int(n_vertices),
        }
        clean_series[mkey] = clean_pts

    for mkey, reason in raw_skipped.items():
        if mkey not in PERMITTED_MODEL_KEYS:
            return None, None, None, f"Malformed diagnostics JSON: unknown skipped ROC model '{mkey}'."
        if mkey in clean_meta:
            return None, None, None, f"Malformed diagnostics JSON: model '{mkey}' cannot be both plotted and skipped."
        if not isinstance(reason, str) or not reason.strip():
            return None, None, None, f"Malformed diagnostics JSON: invalid skip reason for '{mkey}'."
        clean_skipped[mkey] = reason

    return clean_meta, clean_series, clean_skipped, None


def _sanitize_scatter(raw_scatter: Any, n_test_samples: int, declared_scatter: Any) -> Tuple[Optional[List[Dict[str, float]]], Optional[str]]:
    if not isinstance(raw_scatter, list):
        return None, "Malformed diagnostics JSON: invalid 'actual_vs_predicted'."
    if len(raw_scatter) > n_test_samples:
        return None, "Malformed diagnostics JSON: scatter observation count exceeds n_test_samples."
    if declared_scatter is not None:
        if not _is_nonneg_int(declared_scatter) or declared_scatter != len(raw_scatter):
            return None, "Malformed diagnostics JSON: inconsistent 'n_scatter_sampled'."

    clean_rows: List[Dict[str, float]] = []
    for row in raw_scatter:
        if not isinstance(row, dict):
            return None, "Malformed diagnostics JSON: non-object scatter entry."
        actual_val = row.get("actual")
        if not _is_finite_number(actual_val):
            return None, "Malformed diagnostics JSON: scatter entry missing finite 'actual' SGPA."
        clean_row: Dict[str, float] = {"actual": float(actual_val)}
        for k, v in row.items():
            if k == "actual" or k not in PERMITTED_MODEL_KEYS:
                continue
            if v is None:
                continue
            if not _is_finite_number(v):
                return None, f"Malformed diagnostics JSON: non-finite scatter prediction for '{k}'."
            clean_row[k] = float(v)
        clean_rows.append(clean_row)
    return clean_rows, None


def _sanitize_provenance(raw_prov: Any) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if raw_prov is None:
        return {}, None
    if not isinstance(raw_prov, dict):
        return None, "Malformed diagnostics JSON: invalid 'provenance'."

    clean_prov: Dict[str, Any] = {}
    for k, v in raw_prov.items():
        if k not in PERMITTED_PROVENANCE_FIELDS:
            continue
        if k in ("seed", "n_zero_actuals_excluded_from_mape", "n_unique_test_students"):
            if not _is_nonneg_int(v):
                return None, f"Malformed diagnostics JSON: invalid provenance integer '{k}'."
            clean_prov[k] = int(v)
        elif k == "source_sha256":
            if v is not None and (not isinstance(v, str) or not _SHA256_RE.match(v)):
                return None, "Malformed diagnostics JSON: invalid provenance 'source_sha256'."
            clean_prov[k] = v
        else:
            if not isinstance(v, str):
                return None, f"Malformed diagnostics JSON: invalid provenance string '{k}'."
            clean_prov[k] = v
    return clean_prov, None


def validate_and_sanitize_diagnostics(payload: Any) -> Dict[str, Any]:
    """Strictly validate and sanitize an evaluation diagnostics payload.

    Rejects malformed nested metrics, out-of-range ROC values, NaN/Inf/booleans,
    inconsistent sample counts, and unknown keys, returning `unavailable_diagnostics_response`
    with an explicit reason. Strips unexpected top-level, scatter, and provenance fields.
    """
    if not isinstance(payload, dict):
        return unavailable_diagnostics_response("Diagnostics payload must be a JSON object.")

    avail = payload.get("available")
    if not isinstance(avail, bool):
        return unavailable_diagnostics_response("Malformed diagnostics JSON: 'available' must be boolean.")
    if not avail:
        reason = payload.get("reason")
        return unavailable_diagnostics_response(str(reason) if isinstance(reason, str) and reason else "Diagnostics unavailable.")

    n_test = payload.get("n_test_samples")
    if not _is_nonneg_int(n_test) or n_test < 1:
        return unavailable_diagnostics_response("Malformed diagnostics JSON: invalid 'n_test_samples'.")

    clean_reg, err = _sanitize_regression_summary(payload.get("regression_summary"), n_test)
    if err or clean_reg is None:
        return unavailable_diagnostics_response(err or "Malformed regression summary.")

    clean_meta, clean_series, clean_skipped, err = _sanitize_roc(
        payload.get("roc_meta"),
        payload.get("roc_series"),
        payload.get("roc_skipped"),
        n_test,
    )
    if err or clean_meta is None or clean_series is None or clean_skipped is None:
        return unavailable_diagnostics_response(err or "Malformed ROC diagnostics.")

    clean_scatter, err = _sanitize_scatter(
        payload.get("actual_vs_predicted"),
        n_test,
        payload.get("n_scatter_sampled"),
    )
    if err or clean_scatter is None:
        return unavailable_diagnostics_response(err or "Malformed scatter diagnostics.")

    clean_prov, err = _sanitize_provenance(payload.get("provenance"))
    if err or clean_prov is None:
        return unavailable_diagnostics_response(err or "Malformed provenance metadata.")

    return {
        "available": True,
        "n_test_samples": int(n_test),
        "n_scatter_sampled": len(clean_scatter),
        "roc_meta": clean_meta,
        "roc_series": clean_series,
        "roc_skipped": clean_skipped,
        "actual_vs_predicted": clean_scatter,
        "regression_summary": clean_reg,
        "provenance": clean_prov,
    }
