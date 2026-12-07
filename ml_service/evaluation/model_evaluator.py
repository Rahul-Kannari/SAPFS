"""
Model Evaluation & Uncertainty Quantification Module (Research-Grade v3)
Strictly separates:
  1. Continuous Regression Metrics (MAE, MSE, RMSE, R2, MedAE, Explained Variance, MBE)
  2. Tolerance Accuracy (±0.25, ±0.50, ±1.00 SGPA — explicitly named tolerance accuracy)
  3. At-Risk Binary Classification Metrics (Positive Class = At-Risk: y < threshold)
  4. Split Conformal Prediction Intervals (empirical coverage & interval width)
  5. Probability Calibration (Platt Sigmoid & Isotonic, Brier Score, Calibration Curve)
"""
import numpy as np
import json
import os
import logging
from typing import Dict, List, Any, Optional, Tuple
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    median_absolute_error,
    explained_variance_score,
    r2_score,
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    average_precision_score,
    matthews_corrcoef,
    confusion_matrix,
    precision_recall_curve,
    brier_score_loss,
)
from sklearn.linear_model import LogisticRegression
from sklearn.isotonic import IsotonicRegression
from sklearn.calibration import calibration_curve

logger = logging.getLogger(__name__)
RESULTS_DIR = os.path.join(os.path.dirname(__file__), "../models")
os.makedirs(RESULTS_DIR, exist_ok=True)


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    err = y_pred - y_true
    abs_err = np.abs(err)

    mae = float(mean_absolute_error(y_true, y_pred))
    mse = float(mean_squared_error(y_true, y_pred))
    rmse = float(np.sqrt(mse))
    r2 = float(r2_score(y_true, y_pred))
    medae = float(median_absolute_error(y_true, y_pred))
    exp_var = float(explained_variance_score(y_true, y_pred))
    mbe = float(np.mean(err))
    mape = float(np.mean(abs_err / np.clip(np.abs(y_true), 0.1, None)) * 100.0)

    tol_025 = float(np.mean(abs_err <= 0.25))
    tol_050 = float(np.mean(abs_err <= 0.50))
    tol_100 = float(np.mean(abs_err <= 1.00))

    return {
        "mae": round(mae, 4),
        "mse": round(mse, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 4),
        "medae": round(medae, 4),
        "explained_variance": round(exp_var, 4),
        "mbe": round(mbe, 4),
        "mape": round(mape, 2),
        "tolerance_acc_025": round(tol_025, 4),
        "tolerance_acc_050": round(tol_050, 4),
        "tolerance_acc_100": round(tol_100, 4),
        # Backward-compatible alias explicitly representing tolerance_acc_050
        "accuracy": round(tol_050, 4),
    }


def compute_classification_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    threshold: float = 6.0,
    y_prob_risk: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """
    Binary At-Risk classification where POSITIVE class (1) = AT-RISK (SGPA < threshold),
    NEGATIVE class (0) = NOT AT-RISK (SGPA >= threshold).
    """
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)

    y_true_risk = (y_true < threshold).astype(int)
    y_pred_risk = (y_pred < threshold).astype(int)

    if y_prob_risk is None:
        # Uncalibrated smooth margin score centered at threshold (higher => higher risk)
        y_prob_risk = 1.0 / (1.0 + np.exp((y_pred - threshold) * 1.5))
    else:
        y_prob_risk = np.asarray(y_prob_risk, dtype=float)

    cm = confusion_matrix(y_true_risk, y_pred_risk, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()

    cls_acc = float(accuracy_score(y_true_risk, y_pred_risk))
    bal_acc = float(balanced_accuracy_score(y_true_risk, y_pred_risk))
    precision = float(precision_score(y_true_risk, y_pred_risk, zero_division=0))
    recall = float(recall_score(y_true_risk, y_pred_risk, zero_division=0))
    specificity = float(tn / (tn + fp)) if (tn + fp) > 0 else 0.0
    f1 = float(f1_score(y_true_risk, y_pred_risk, zero_division=0))
    macro_f1 = float(f1_score(y_true_risk, y_pred_risk, average="macro", zero_division=0))
    mcc = float(matthews_corrcoef(y_true_risk, y_pred_risk)) if len(np.unique(y_true_risk)) > 1 else 0.0

    has_both = len(np.unique(y_true_risk)) > 1
    roc_auc = float(roc_auc_score(y_true_risk, y_prob_risk)) if has_both else 0.5
    pr_auc = float(average_precision_score(y_true_risk, y_prob_risk)) if has_both else 0.0
    brier = float(brier_score_loss(y_true_risk, np.clip(y_prob_risk, 0.0, 1.0)))

    prec_curve, rec_curve, _ = precision_recall_curve(y_true_risk, y_prob_risk)
    pr_curve = {
        "precision": prec_curve[:: max(1, len(prec_curve) // 20)].tolist(),
        "recall": rec_curve[:: max(1, len(rec_curve) // 20)].tolist(),
    }

    return {
        "threshold": threshold,
        "positive_class": f"at_risk (<{threshold})",
        "cls_accuracy": round(cls_acc, 4),
        "balanced_accuracy": round(bal_acc, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "specificity": round(specificity, 4),
        "f1_score": round(f1, 4),
        "macro_f1": round(macro_f1, 4),
        "mcc": round(mcc, 4),
        "roc_auc": round(roc_auc, 4),
        "pr_auc": round(pr_auc, 4),
        "avg_precision": round(pr_auc, 4),
        "brier_score": round(brier, 4),
        "confusion_matrix": cm.tolist(),
        "pr_curve": pr_curve,
        "tp": int(tp),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "prevalence": round(float(y_true_risk.mean()), 4),
    }


class SplitConformalRegressor:
    """Distribution-free split conformal prediction intervals for continuous SGPA forecasts."""

    def __init__(self, alphas: Tuple[float, ...] = (0.10, 0.05)):
        self.alphas = alphas
        self.quantiles: Dict[float, float] = {}

    def fit(self, y_cal_true: np.ndarray, y_cal_pred: np.ndarray):
        residuals = np.abs(np.asarray(y_cal_true) - np.asarray(y_cal_pred))
        n = len(residuals)
        for alpha in self.alphas:
            # Finite-sample conformal quantile: ceil((n+1)*(1-alpha))/n
            q_level = min(1.0, np.ceil((n + 1) * (1.0 - alpha)) / max(n, 1))
            self.quantiles[alpha] = float(np.quantile(residuals, q_level))
        return self

    def predict_intervals(
        self, y_pred: np.ndarray, alpha: float = 0.10, clip_range: Tuple[float, float] = (0.0, 10.0)
    ) -> Tuple[np.ndarray, np.ndarray]:
        q = self.quantiles.get(alpha, 1.0)
        lo = np.clip(y_pred - q, clip_range[0], clip_range[1])
        hi = np.clip(y_pred + q, clip_range[0], clip_range[1])
        return lo, hi

    def evaluate(
        self, y_test_true: np.ndarray, y_test_pred: np.ndarray, clip_range: Tuple[float, float] = (0.0, 10.0)
    ) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for alpha in self.alphas:
            lo, hi = self.predict_intervals(y_test_pred, alpha=alpha, clip_range=clip_range)
            covered = (y_test_true >= lo) & (y_test_true <= hi)
            cov_pct = float(np.mean(covered))
            width = float(np.mean(hi - lo))
            nominal = int(round((1.0 - alpha) * 100))
            out[f"conformal_{nominal}"] = {
                "nominal_coverage": round(1.0 - alpha, 2),
                "empirical_coverage": round(cov_pct, 4),
                "avg_interval_width": round(width, 4),
                "half_width_quantile": round(self.quantiles[alpha], 4),
            }
        return out


class RiskProbabilityCalibrator:
    """Calibrates continuous SGPA predictions into well-calibrated At-Risk probabilities."""

    def __init__(self, threshold: float = 6.0):
        self.threshold = threshold
        self.platt = LogisticRegression(C=1.0, solver="lbfgs")
        self.isotonic = IsotonicRegression(out_of_bounds="clip")
        self.is_fitted = False

    def fit(self, y_cal_true: np.ndarray, y_cal_pred: np.ndarray):
        y_bin = (np.asarray(y_cal_true) < self.threshold).astype(int)
        margin = (self.threshold - np.asarray(y_cal_pred)).reshape(-1, 1)
        if len(np.unique(y_bin)) > 1:
            self.platt.fit(margin, y_bin)
            self.isotonic.fit(margin.ravel(), y_bin)
            self.is_fitted = True
        return self

    def predict_proba(self, y_pred: np.ndarray, method: str = "isotonic") -> np.ndarray:
        margin = (self.threshold - np.asarray(y_pred)).reshape(-1, 1)
        if not self.is_fitted:
            return 1.0 / (1.0 + np.exp(-margin.ravel() * 1.5))
        if method == "platt":
            return self.platt.predict_proba(margin)[:, 1]
        return np.clip(self.isotonic.predict(margin.ravel()), 0.0, 1.0)

    def evaluate(self, y_test_true: np.ndarray, y_test_pred: np.ndarray) -> Dict[str, Any]:
        y_bin = (np.asarray(y_test_true) < self.threshold).astype(int)
        raw_prob = 1.0 / (1.0 + np.exp((np.asarray(y_test_pred) - self.threshold) * 1.5))
        platt_prob = self.predict_proba(y_test_pred, method="platt")
        iso_prob = self.predict_proba(y_test_pred, method="isotonic")

        res = {}
        for name, probs in [("uncalibrated", raw_prob), ("platt_sigmoid", platt_prob), ("isotonic", iso_prob)]:
            frac_pos, mean_pred = calibration_curve(y_bin, probs, n_bins=10, strategy="uniform")
            res[name] = {
                "brier_score": round(float(brier_score_loss(y_bin, probs)), 4),
                "ece": round(float(np.mean(np.abs(frac_pos - mean_pred))), 4) if len(frac_pos) else 0.0,
                "fraction_of_positives": [round(float(x), 4) for x in frac_pos],
                "mean_predicted_value": [round(float(x), 4) for x in mean_pred],
            }
        return res


def evaluate_all_models(
    models: Dict[str, Any],
    X_test: np.ndarray,
    y_test: np.ndarray,
    feature_names: List[str],
    threshold: float = 6.0,
) -> Dict[str, Any]:
    results: Dict[str, Any] = {}
    for name, model in models.items():
        try:
            y_pred = np.clip(model.predict(X_test).flatten(), 0, 10)
            reg_m = compute_regression_metrics(y_test, y_pred)
            cls_m = compute_classification_metrics(y_test, y_pred, threshold=threshold)
            feat_imp = {}
            if hasattr(model, "feature_importances_"):
                feat_imp = dict(zip(feature_names, model.feature_importances_.tolist()))
                feat_imp = dict(sorted(feat_imp.items(), key=lambda x: -x[1]))
            results[name] = {**reg_m, **cls_m, "feature_importance": feat_imp, "n_test_samples": len(y_test)}
        except Exception as e:
            logger.error(f"[Evaluator] {name} failed: {e}")
            results[name] = {"error": str(e)}

    metrics_order = [
        "mae", "rmse", "r2", "medae", "mbe",
        "tolerance_acc_050", "cls_accuracy", "balanced_accuracy",
        "precision", "recall", "specificity", "f1_score", "macro_f1", "mcc", "roc_auc", "pr_auc", "brier_score",
    ]
    results["_comparison"] = {
        m: {name: results[name].get(m, "N/A") for name in results if not name.startswith("_")}
        for m in metrics_order
    }
    valid_models = [k for k in results if not k.startswith("_") and "mae" in results[k]]
    if valid_models:
        best = min(valid_models, key=lambda k: results[k]["mae"])
        results["_best_model"] = {"model": best, "mae": results[best]["mae"], "r2": results[best]["r2"]}
    return results


def evaluate_risk_classification(
    y_true_risk: np.ndarray,
    y_pred_risk: np.ndarray,
    labels: Optional[List[str]] = None,
) -> Dict[str, Any]:
    from sklearn.metrics import classification_report
    labels = labels or ["safe", "moderate", "high", "critical"]
    acc = float(accuracy_score(y_true_risk, y_pred_risk))
    report = classification_report(y_true_risk, y_pred_risk, target_names=labels, output_dict=True, zero_division=0)
    cm = confusion_matrix(y_true_risk, y_pred_risk).tolist()
    return {
        "accuracy": round(acc, 4),
        "classification_report": report,
        "confusion_matrix": cm,
        "labels": labels,
    }
