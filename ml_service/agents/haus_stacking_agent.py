"""
HAUS-SAPFS: History-Adaptive and Uncertainty-Aware Hybrid Stacking Agent
Proposed Research Contribution Module (Phase II)

For model m in {XGBoost, LightGBM, CatBoost, Random Forest, BiLSTM-Attention}:
    g_m(x) = W_m * z_meta(x) + b_m
    w_m(x) = exp(g_m(x)) / sum_j exp(g_j(x))
    y_hat(x) = sum_m w_m(x) * f_m(x)

Properties enforced strictly:
  - Non-negative simplex weights: w_m(x) >= 0, sum_m w_m(x) = 1
  - Gating weights learned strictly from out-of-fold (OOF) base predictions on training folds
  - Causal gating meta-features z_meta(x) depend ONLY on cutoff observations t and base predictions
  - Regularized L-BFGS-B optimization with L2 weight decay to prevent overfitting
  - Supports both continuous regression (MSE/Huber) and binary probability ensembles (log-loss)
"""
import numpy as np
import pandas as pd
import logging
from typing import Dict, List, Tuple, Optional, Any
from scipy.optimize import minimize
from scipy.special import softmax, expit
from sklearn.preprocessing import StandardScaler

logger = logging.getLogger(__name__)


def compute_disagreement_metrics(base_matrix: np.ndarray) -> Dict[str, np.ndarray]:
    """
    Calculate base-learner disagreement:
        D(x) = sqrt( (1/M) * sum_m (f_m(x) - f_bar(x))^2 )
    and tree-vs-sequence divergence when M >= 5.
    """
    mat = np.asarray(base_matrix, dtype=float)
    f_bar = np.mean(mat, axis=1)
    d_std = np.sqrt(np.mean((mat - f_bar[:, None]) ** 2, axis=1))
    iqr = np.percentile(mat, 75, axis=1) - np.percentile(mat, 25, axis=1)
    if mat.shape[1] >= 5:
        tree_mean = np.mean(mat[:, :4], axis=1)
        tree_seq_gap = np.abs(tree_mean - mat[:, -1])
    else:
        tree_seq_gap = np.zeros(len(mat), dtype=float)
    return {
        "base_mean": f_bar,
        "disagreement_d": d_std,
        "disagreement_iqr": iqr,
        "tree_seq_gap": tree_seq_gap,
    }


def extract_history_meta_features(
    df_raw: pd.DataFrame,
    features_df: pd.DataFrame,
    base_preds: Dict[str, np.ndarray],
    model_order: List[str],
    include_disagreement: bool = True,
    include_history_features: bool = True,
    raw_feature_cols: Optional[List[str]] = None,
) -> Tuple[np.ndarray, List[str]]:
    """
    Construct strictly causal gating & uncertainty meta-features available at prediction cutoff t.
    Never accesses next_sgpa or future semesters.
    """
    n = len(df_raw)
    base_mat = np.column_stack([base_preds[m] for m in model_order])
    dis = compute_disagreement_metrics(base_mat)

    cols: Dict[str, np.ndarray] = {}

    if raw_feature_cols is None:
        raw_feature_cols = [
            c for c in df_raw.columns
            if c not in ("student_id", "next_sgpa", "semester", "is_at_risk")
        ]

    if len(raw_feature_cols) > 0:
        miss_frac = df_raw[raw_feature_cols].isna().mean(axis=1).values.astype(float)
    else:
        miss_frac = np.zeros(n, dtype=float)

    if include_history_features:
        if "semester" in df_raw.columns:
            sem = df_raw["semester"].fillna(1).values.astype(float)
        else:
            sem = np.ones(n, dtype=float)
        cols["history_len_norm"] = np.clip(sem / 4.0, 0.25, 2.0)
        cols["is_cold_start"] = (sem <= 1.0).astype(float)
        cols["has_seq_3plus"] = (sem >= 3.0).astype(float)
        cols["completeness"] = 1.0 - miss_frac

        for f_name, col_out in [
            ("sgpa_volatility", "sgpa_volatility_z"),
            ("performance_delta", "abs_momentum_z"),
            ("attendance_trend", "abs_att_trend_z"),
        ]:
            if f_name in features_df.columns:
                vals = features_df[f_name].fillna(0.0).values.astype(float)
                cols[col_out] = np.abs(vals) if "abs_" in col_out else vals
            else:
                cols[col_out] = np.zeros(n, dtype=float)
    else:
        # Constant bias-only history baseline for ablation comparisons
        cols["completeness"] = 1.0 - miss_frac

    if include_disagreement:
        cols["disagreement_d"] = dis["disagreement_d"]
        cols["tree_seq_gap"] = dis["tree_seq_gap"]

    meta_names = list(cols.keys())
    Z = np.column_stack([cols[k] for k in meta_names]) if meta_names else np.zeros((n, 1), dtype=float)
    return Z, meta_names


class HistoryAdaptiveGatingRegressor:
    """
    Lightweight L2-regularized Softmax Gating Network trained on OOF base predictions:
        w(x) = softmax(Z_scaled(x) @ W + b)
        y_hat(x) = sum_m w_m(x) * f_m(x)
    """

    def __init__(
        self,
        model_names: List[str],
        task: str = "regression",
        l2_reg: float = 25.0,
        entropy_reg: float = 0.005,
        temperature: float = 1.0,
        seed: int = 42,
    ):
        self.model_names = list(model_names)
        self.n_models = len(model_names)
        self.task = task
        self.l2_reg = l2_reg
        self.entropy_reg = entropy_reg
        self.temperature = temperature
        self.seed = seed

        self.scaler = StandardScaler()
        self.W: Optional[np.ndarray] = None  # shape (D_meta, M)
        self.b: Optional[np.ndarray] = None  # shape (M,)
        self.meta_feature_names: List[str] = []
        self.is_fitted = False

    def fit(
        self,
        F_oof: np.ndarray,
        Z_meta: np.ndarray,
        y_true: np.ndarray,
        meta_feature_names: Optional[List[str]] = None,
    ):
        F = np.asarray(F_oof, dtype=float)
        Z = np.asarray(Z_meta, dtype=float)
        y = np.asarray(y_true, dtype=float)
        n, d_meta = Z.shape
        m_cnt = F.shape[1]
        assert m_cnt == self.n_models, f"Expected {self.n_models} base models, got {m_cnt}"

        self.meta_feature_names = list(meta_feature_names) if meta_feature_names else [f"z_{i}" for i in range(d_meta)]
        Zs = self.scaler.fit_transform(Z) if d_meta > 0 else np.zeros((n, 0))

        # Parameter vector theta = [W.ravel(), b]
        n_params = d_meta * m_cnt + m_cnt
        theta0 = np.zeros(n_params, dtype=float)

        # Warm-start bias b using inverse-MSE relative log performance of OOF base models
        if self.task == "regression":
            errs = np.mean((F - y[:, None]) ** 2, axis=0)
        else:
            probs = np.clip(F, 1e-6, 1.0 - 1e-6)
            errs = -np.mean(y[:, None] * np.log(probs) + (1.0 - y[:, None]) * np.log(1.0 - probs), axis=0)
        rel = -(errs - np.min(errs)) / max(1e-4, np.std(errs) + 1e-4)
        theta0[d_meta * m_cnt :] = np.clip(rel * 0.5, -1.0, 1.0)

        def loss_and_grad(theta: np.ndarray):
            W = theta[: d_meta * m_cnt].reshape(d_meta, m_cnt)
            b = theta[d_meta * m_cnt :]
            logits = (Zs @ W + b) / self.temperature
            w = softmax(logits, axis=1)  # (N, M)
            y_hat = np.sum(w * F, axis=1)

            if self.task == "regression":
                diff = y_hat - y
                data_loss = 0.5 * np.mean(diff ** 2)
                dL_dyhat = diff / n
            else:
                p_hat = np.clip(y_hat, 1e-6, 1.0 - 1e-6)
                data_loss = -np.mean(y * np.log(p_hat) + (1.0 - y) * np.log(1.0 - p_hat))
                dL_dyhat = ((p_hat - y) / (p_hat * (1.0 - p_hat) + 1e-8)) / n
                # Clip gradient for numerical safety in binary BCE combination
                dL_dyhat = np.clip(dL_dyhat, -5.0 / n, 5.0 / n)

            # Regularization: L2 on W (and mild centering L2 on b) minus mild entropy bonus
            reg_loss = 0.5 * (self.l2_reg / max(1, n)) * (np.sum(W ** 2) + 0.1 * np.sum(b ** 2))
            log_w = np.log(np.clip(w, 1e-9, 1.0))
            entropy = -np.mean(np.sum(w * log_w, axis=1))
            total_loss = float(data_loss + reg_loss - self.entropy_reg * entropy)

            # Backprop through y_hat = sum_m w_m * F_m and softmax
            dL_dw = dL_dyhat[:, None] * F
            # Entropy bonus gradient: d(-sum w log w)/dw = -(log w + 1) -> subtracting entropy gives +(log_w + 1)/n * entropy_reg
            dL_dw += (self.entropy_reg / n) * (log_w + 1.0)

            # Softmax Jacobian: dL/dlogits = w * (dL/dw - sum_j w_j * dL/dw_j) / temperature
            dot = np.sum(w * dL_dw, axis=1, keepdims=True)
            dL_dlogits = w * (dL_dw - dot) / self.temperature

            dL_dW = Zs.T @ dL_dlogits + (self.l2_reg / max(1, n)) * W
            dL_db = np.sum(dL_dlogits, axis=0) + 0.1 * (self.l2_reg / max(1, n)) * b

            grad = np.concatenate([dL_dW.ravel(), dL_db])
            return total_loss, grad

        res = minimize(
            loss_and_grad,
            theta0,
            jac=True,
            method="L-BFGS-B",
            options={"maxiter": 250, "ftol": 1e-9},
        )
        self.W = res.x[: d_meta * m_cnt].reshape(d_meta, m_cnt)
        self.b = res.x[d_meta * m_cnt :]
        self.is_fitted = True
        return self

    def predict_weights(self, Z_meta: np.ndarray) -> np.ndarray:
        if not self.is_fitted or self.W is None or self.b is None:
            return np.full((len(Z_meta), self.n_models), 1.0 / self.n_models, dtype=float)
        Z = np.asarray(Z_meta, dtype=float)
        Zs = self.scaler.transform(Z) if Z.shape[1] > 0 else np.zeros((len(Z), 0))
        logits = (Zs @ self.W + self.b) / self.temperature
        return softmax(logits, axis=1)

    def predict(
        self,
        F_base: np.ndarray,
        Z_meta: np.ndarray,
        clip_range: Tuple[float, float] = (0.0, 10.0),
    ) -> Tuple[np.ndarray, np.ndarray]:
        F = np.asarray(F_base, dtype=float)
        w = self.predict_weights(Z_meta)
        y_hat = np.sum(w * F, axis=1)
        if clip_range is not None:
            y_hat = np.clip(y_hat, clip_range[0], clip_range[1])
        return y_hat, w

    def get_summary(self, Z_meta: Optional[np.ndarray] = None) -> Dict[str, Any]:
        summary: Dict[str, Any] = {
            "model_names": self.model_names,
            "meta_feature_names": self.meta_feature_names,
            "l2_reg": self.l2_reg,
            "entropy_reg": self.entropy_reg,
            "bias": {m: round(float(self.b[i]), 4) for i, m in enumerate(self.model_names)} if self.b is not None else {},
        }
        if Z_meta is not None:
            w = self.predict_weights(Z_meta)
            summary["mean_weights"] = {m: round(float(np.mean(w[:, i])), 4) for i, m in enumerate(self.model_names)}
            summary["std_weights"] = {m: round(float(np.std(w[:, i])), 4) for i, m in enumerate(self.model_names)}
        if self.W is not None:
            summary["gating_weight_matrix"] = {
                fn: {m: round(float(self.W[r_i, m_i]), 4) for m_i, m in enumerate(self.model_names)}
                for r_i, fn in enumerate(self.meta_feature_names)
            }
        return summary
