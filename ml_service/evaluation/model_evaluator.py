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


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Optional[float]]:
    """
    Compute continuous regression metrics.
    MAPE Policy: Percentage scale (0-100%); computed strictly over finite pairs with
    |actual| > 1e-9 (zero actuals excluded explicitly; returns None when undefined).
    """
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
    nonzero = np.isfinite(y_true) & np.isfinite(y_pred) & (np.abs(y_true) > 1e-9)
    mape: Optional[float] = (
        round(float(np.mean(abs_err[nonzero] / np.abs(y_true[nonzero])) * 100.0), 2)
        if np.any(nonzero)
        else None
    )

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
        "mape": mape,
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


class NormalizedConformalRegressor:
    """
    Heteroscedastic Normalized Split Conformal Prediction:
      1. Estimates positive uncertainty scale sigma(x) strictly on training OOF residuals:
           log(|y_oof - y_hat_oof| + eps) ~ Ridge(u(x))
      2. Calibrates normalized scores s_i = |y_i - y_hat_i| / sigma(x_i) on disjoint df_cal
         (supporting both observation-level and student-cluster quantiles).
      3. Constructs adaptive intervals C_alpha(x) = [y_hat - q_alpha * sigma(x), y_hat + q_alpha * sigma(x)].
    """

    def __init__(self, alphas: Tuple[float, ...] = (0.10, 0.05), min_sigma: float = 0.15, max_sigma: float = 2.50):
        from sklearn.linear_model import Ridge
        from sklearn.preprocessing import StandardScaler

        self.alphas = alphas
        self.min_sigma = min_sigma
        self.max_sigma = max_sigma
        self.scale_scaler = StandardScaler()
        self.scale_model = Ridge(alpha=20.0)
        self.fallback_sigma = 0.50
        self.quantiles: Dict[float, float] = {}
        self.cluster_quantiles: Dict[float, float] = {}
        self.is_scale_fitted = False

    def fit_difficulty_estimator(self, X_meta_train: np.ndarray, y_train_true: np.ndarray, y_train_pred: np.ndarray):
        abs_res = np.abs(np.asarray(y_train_true, dtype=float) - np.asarray(y_train_pred, dtype=float))
        self.fallback_sigma = float(np.clip(np.mean(abs_res), self.min_sigma, self.max_sigma))
        X_m = np.asarray(X_meta_train, dtype=float)
        if len(X_m) >= 20 and X_m.shape[1] >= 1:
            Xs = self.scale_scaler.fit_transform(X_m)
            y_log = np.log(abs_res + 0.05)
            self.scale_model.fit(Xs, y_log)
            self.is_scale_fitted = True
        return self

    def predict_sigma(self, X_meta: np.ndarray) -> np.ndarray:
        if not self.is_scale_fitted:
            return np.full(len(X_meta), self.fallback_sigma, dtype=float)
        Xs = self.scale_scaler.transform(np.asarray(X_meta, dtype=float))
        raw_log = self.scale_model.predict(Xs)
        sigma = np.exp(np.clip(raw_log, np.log(self.min_sigma), np.log(self.max_sigma)))
        return np.clip(sigma, self.min_sigma, self.max_sigma)

    def fit(
        self,
        y_cal_true: np.ndarray,
        y_cal_pred: np.ndarray,
        X_meta_cal: np.ndarray,
        cal_student_ids: Optional[np.ndarray] = None,
    ):
        sigmas = self.predict_sigma(X_meta_cal)
        scores = np.abs(np.asarray(y_cal_true, dtype=float) - np.asarray(y_cal_pred, dtype=float)) / sigmas
        n = len(scores)
        for alpha in self.alphas:
            q_level = min(1.0, np.ceil((n + 1) * (1.0 - alpha)) / max(n, 1))
            self.quantiles[alpha] = float(np.quantile(scores, q_level))

            if cal_student_ids is not None and len(np.unique(cal_student_ids)) >= 10:
                sids = np.asarray(cal_student_ids)
                # Student-cluster conservative max score per student
                cluster_max = np.array([np.max(scores[sids == s]) for s in np.unique(sids)], dtype=float)
                m_c = len(cluster_max)
                q_c_level = min(1.0, np.ceil((m_c + 1) * (1.0 - alpha)) / max(m_c, 1))
                self.cluster_quantiles[alpha] = float(np.quantile(cluster_max, q_c_level))
            else:
                self.cluster_quantiles[alpha] = self.quantiles[alpha]
        return self

    def predict_intervals(
        self,
        y_pred: np.ndarray,
        X_meta: np.ndarray,
        alpha: float = 0.10,
        use_cluster_quantile: bool = False,
        clip_range: Tuple[float, float] = (0.0, 10.0),
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        sigma = self.predict_sigma(X_meta)
        q_dict = self.cluster_quantiles if use_cluster_quantile and self.cluster_quantiles else self.quantiles
        q = q_dict.get(alpha, 1.96)
        half = q * sigma
        lo = np.clip(y_pred - half, clip_range[0], clip_range[1])
        hi = np.clip(y_pred + half, clip_range[0], clip_range[1])
        return lo, hi, sigma

    def evaluate(
        self,
        y_test_true: np.ndarray,
        y_test_pred: np.ndarray,
        X_meta_test: np.ndarray,
        clip_range: Tuple[float, float] = (0.0, 10.0),
        use_cluster_quantile: bool = False,
    ) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        for alpha in self.alphas:
            lo, hi, sigma = self.predict_intervals(
                y_test_pred, X_meta_test, alpha=alpha, use_cluster_quantile=use_cluster_quantile, clip_range=clip_range
            )
            covered = (y_test_true >= lo) & (y_test_true <= hi)
            widths = hi - lo
            nominal = int(round((1.0 - alpha) * 100))
            out[f"normalized_conformal_{nominal}"] = {
                "nominal_coverage": round(1.0 - alpha, 2),
                "empirical_coverage": round(float(np.mean(covered)), 4),
                "avg_interval_width": round(float(np.mean(widths)), 4),
                "width_std": round(float(np.std(widths)), 4),
                "width_q10": round(float(np.quantile(widths, 0.10)), 4),
                "width_q90": round(float(np.quantile(widths, 0.90)), 4),
                "mean_sigma": round(float(np.mean(sigma)), 4),
            }
        return out


class UncertaintyAwareReviewPolicy:
    """
    Multi-criteria uncertainty-aware academic triage policy replacing naive threshold-only alerts.
    Outcomes:
      - 'Routine monitoring'
      - 'Preventive academic support'
      - 'Priority faculty review'
      - 'Insufficient evidence - manual assessment required'
    Note: Students are never labeled failing solely because their conformal interval spans the cutoff.
    """

    OUTCOMES = (
        "Routine monitoring",
        "Preventive academic support",
        "Priority faculty review",
        "Insufficient evidence - manual assessment required",
    )

    def __init__(
        self,
        threshold: float = 6.0,
        high_risk_prob: float = 0.60,
        mod_risk_prob: float = 0.30,
        min_completeness: float = 0.85,
        disagreement_threshold: float = 0.35,
    ):
        self.threshold = threshold
        self.high_risk_prob = high_risk_prob
        self.mod_risk_prob = mod_risk_prob
        self.min_completeness = min_completeness
        self.disagreement_threshold = disagreement_threshold

    def decide_single(
        self,
        predicted_sgpa: float,
        calibrated_risk_prob: float,
        interval_90: Tuple[float, float],
        disagreement_d: float,
        completeness: float = 1.0,
    ) -> str:
        lo, hi = float(interval_90[0]), float(interval_90[1])
        crosses_boundary = (lo < self.threshold) and (hi >= self.threshold)
        high_disagreement = float(disagreement_d) >= self.disagreement_threshold

        # Defer to human advisor when input history is incomplete or boundary uncertainty is high
        if float(completeness) < self.min_completeness or (high_disagreement and crosses_boundary and 0.25 <= calibrated_risk_prob <= 0.70):
            return "Insufficient evidence - manual assessment required"

        # High confidence high-risk flag
        if calibrated_risk_prob >= self.high_risk_prob or (predicted_sgpa < self.threshold and calibrated_risk_prob >= 0.45):
            return "Priority faculty review"

        # Moderate / preventive boundary support
        if calibrated_risk_prob >= self.mod_risk_prob or (lo < self.threshold and calibrated_risk_prob >= 0.22):
            return "Preventive academic support"

        return "Routine monitoring"

    def evaluate_policy(
        self,
        y_true: np.ndarray,
        y_pred: np.ndarray,
        risk_probs: np.ndarray,
        lo90: np.ndarray,
        hi90: np.ndarray,
        disagreement_d: np.ndarray,
        completeness: np.ndarray,
    ) -> Dict[str, Any]:
        y_true_risk = (np.asarray(y_true) < self.threshold).astype(int)
        n = len(y_true_risk)

        # Baseline fixed threshold rule (y_pred < threshold)
        base_flag = (np.asarray(y_pred) < self.threshold).astype(int)
        base_tp = int(np.sum((base_flag == 1) & (y_true_risk == 1)))
        base_fp = int(np.sum((base_flag == 1) & (y_true_risk == 0)))
        base_fn = int(np.sum((base_flag == 0) & (y_true_risk == 1)))
        base_tn = int(np.sum((base_flag == 0) & (y_true_risk == 0)))

        decisions = [
            self.decide_single(y_pred[i], risk_probs[i], (lo90[i], hi90[i]), disagreement_d[i], completeness[i])
            for i in range(n)
        ]
        dec_arr = np.array(decisions)
        counts = {o: int(np.sum(dec_arr == o)) for o in self.OUTCOMES}

        # Escalated = Priority OR Preventive OR Manual; Automated = non-Manual
        auto_mask = dec_arr != "Insufficient evidence - manual assessment required"
        # Actionable alert (Priority + Preventive) + Manual review catches at-risk
        action_flag = np.isin(dec_arr, ["Priority faculty review", "Preventive academic support"])
        all_review_flag = dec_arr != "Routine monitoring"

        # Within automated decisions (selective prediction coverage)
        auto_correct = int(np.sum((action_flag[auto_mask]) == (y_true_risk[auto_mask] == 1))) if np.any(auto_mask) else 0
        auto_err = 1.0 - (auto_correct / max(1, int(np.sum(auto_mask))))

        # Sensitivity / FPR comparing Total Escalation (Priority+Preventive+Manual) and Automated Priority+Preventive
        pol_tp = int(np.sum(all_review_flag & (y_true_risk == 1)))
        pol_fp = int(np.sum(all_review_flag & (y_true_risk == 0)))
        pol_fn = int(np.sum((~all_review_flag) & (y_true_risk == 1)))
        pol_tn = int(np.sum((~all_review_flag) & (y_true_risk == 0)))

        prio_mask = dec_arr == "Priority faculty review"
        prio_tp = int(np.sum(prio_mask & (y_true_risk == 1)))

        return {
            "n_samples": int(n),
            "baseline_fixed_threshold": {
                "recall": round(base_tp / max(1, base_tp + base_fn), 4),
                "fnr": round(base_fn / max(1, base_tp + base_fn), 4),
                "fpr": round(base_fp / max(1, base_fp + base_tn), 4),
                "review_workload_pct": round(float(np.mean(base_flag)) * 100.0, 2),
                "automation_coverage_pct": 100.0,
                "selective_error_rate": round(1.0 - ((base_tp + base_tn) / max(1, n)), 4),
            },
            "uncertainty_aware_policy": {
                "outcome_counts": counts,
                "risk_recall_with_triage": round(pol_tp / max(1, pol_tp + pol_fn), 4),
                "fnr_with_triage": round(pol_fn / max(1, pol_tp + pol_fn), 4),
                "fpr_with_triage": round(pol_fp / max(1, pol_fp + pol_tn), 4),
                "priority_only_precision": round(prio_tp / max(1, int(np.sum(prio_mask))), 4),
                "total_review_workload_pct": round(float(np.mean(all_review_flag)) * 100.0, 2),
                "priority_plus_manual_workload_pct": round(float(np.mean(np.isin(dec_arr, ["Priority faculty review", "Insufficient evidence - manual assessment required"]))) * 100.0, 2),
                "automation_coverage_pct": round(float(np.mean(auto_mask)) * 100.0, 2),
                "selective_prediction_error_on_automated": round(float(auto_err), 4),
            },
        }
