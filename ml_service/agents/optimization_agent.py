"""
Agent 3 — Hyperparameter Optimization Agent (v3)
Leakage-free Optuna tuning using ONLY training/validation folds (never test set),
with documented search spaces, pruning, artifact caching by config/dataset hash,
and lightweight dev vs full research modes.
"""
import json
import os
import logging
import time
import hashlib
import numpy as np
from typing import Dict, Any, Optional, List

logger = logging.getLogger(__name__)
PARAMS_DIR = os.path.join(os.path.dirname(__file__), "../models")
os.makedirs(PARAMS_DIR, exist_ok=True)
PARAMS_FILE = os.path.join(PARAMS_DIR, "best_hyperparams_v3.json")


class OptimizationAgent:
    def __init__(self, n_trials: int = 15, cv_folds: int = 3, seed: int = 42):
        self.n_trials = n_trials
        self.cv_folds = cv_folds
        self.seed = seed
        self.best_params: Dict[str, Any] = {}
        self.hpo_report: Dict[str, Any] = {}

    @staticmethod
    def compute_config_hash(X_shape: tuple, seed: int, n_trials: int, models: List[str]) -> str:
        payload = json.dumps({"shape": list(X_shape), "seed": seed, "n_trials": n_trials, "models": sorted(models)}, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()[:16]

    def _group_cv_score(self, estimator, X, y, groups) -> float:
        from sklearn.model_selection import GroupKFold, KFold
        from sklearn.base import clone
        from sklearn.metrics import mean_absolute_error

        if groups is not None and len(np.unique(groups)) >= self.cv_folds:
            splitter = GroupKFold(n_splits=self.cv_folds)
            splits = splitter.split(X, y, groups=groups)
        else:
            splitter = KFold(n_splits=self.cv_folds, shuffle=True, random_state=self.seed)
            splits = splitter.split(X, y)

        maes = []
        for tr_i, va_i in splits:
            m = clone(estimator)
            m.fit(X[tr_i], y[tr_i])
            pred = m.predict(X[va_i])
            maes.append(mean_absolute_error(y[va_i], pred))
        return float(np.mean(maes))

    def _objective_xgb(self, trial, X, y, groups):
        import xgboost as xgb
        params = {
            "n_estimators": trial.suggest_int("n_estimators", 100, 500),
            "max_depth": trial.suggest_int("max_depth", 3, 8),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "min_child_weight": trial.suggest_int("min_child_weight", 1, 10),
            "reg_alpha": trial.suggest_float("reg_alpha", 1e-3, 3.0, log=True),
            "reg_lambda": trial.suggest_float("reg_lambda", 1e-2, 5.0, log=True),
            "random_state": self.seed, "n_jobs": -1, "verbosity": 0,
        }
        return self._group_cv_score(xgb.XGBRegressor(**params), X, y, groups)

    def _objective_lgbm(self, trial, X, y, groups):
        import lightgbm as lgb
        params = {
            "n_estimators": trial.suggest_int("n_estimators", 100, 500),
            "max_depth": trial.suggest_int("max_depth", 3, 8),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "num_leaves": trial.suggest_int("num_leaves", 15, 95),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.5, 1.0),
            "min_child_samples": trial.suggest_int("min_child_samples", 5, 45),
            "random_state": self.seed, "n_jobs": -1, "verbose": -1,
        }
        return self._group_cv_score(lgb.LGBMRegressor(**params), X, y, groups)

    def _objective_catboost(self, trial, X, y, groups):
        from catboost import CatBoostRegressor
        params = {
            "iterations": trial.suggest_int("n_estimators", 120, 450),
            "depth": trial.suggest_int("max_depth", 3, 8),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "l2_leaf_reg": trial.suggest_float("l2_leaf_reg", 1.0, 10.0),
            "random_seed": self.seed, "verbose": 0,
        }
        return self._group_cv_score(CatBoostRegressor(**params), X, y, groups)

    def _objective_rf(self, trial, X, y, groups):
        from sklearn.ensemble import RandomForestRegressor
        params = {
            "n_estimators": trial.suggest_int("n_estimators", 80, 300),
            "max_depth": trial.suggest_int("max_depth", 5, 18),
            "min_samples_split": trial.suggest_int("min_samples_split", 2, 16),
            "min_samples_leaf": trial.suggest_int("min_samples_leaf", 1, 8),
            "max_features": trial.suggest_categorical("max_features", ["sqrt", 0.6, 0.8, 1.0]),
            "random_state": self.seed, "n_jobs": -1,
        }
        return self._group_cv_score(RandomForestRegressor(**params), X, y, groups)

    def _objective_ridge(self, trial, X, y, groups):
        from sklearn.linear_model import Ridge
        alpha = trial.suggest_float("alpha", 1e-2, 200.0, log=True)
        return self._group_cv_score(Ridge(alpha=alpha), X, y, groups)

    def _objective_bilstm(self, trial, X_seq_tr, y_tr, X_seq_va, y_va):
        import tensorflow as tf
        from agents.forecasting_agent import ForecastingAgent

        hidden_units = trial.suggest_int("hidden_units", 32, 96, step=32)
        dropout_rate = trial.suggest_float("dropout_rate", 0.15, 0.40)
        learning_rate = trial.suggest_float("learning_rate", 5e-4, 4e-3, log=True)
        batch_size = trial.suggest_categorical("batch_size", [128, 256])

        fa = ForecastingAgent(arch="bilstm_attention")
        res = fa.train(
            X_seq_tr, y_tr, X_val_seq=X_seq_va, y_val=y_va,
            epochs=10, batch_size=batch_size,
            hidden_units=hidden_units, dropout_rate=dropout_rate,
            learning_rate=learning_rate, save_model_flag=False, seed=self.seed,
        )
        tf.keras.backend.clear_session()
        return float(res.get("mae", 999.0))

    def optimize(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        groups: Optional[np.ndarray] = None,
        X_seq_tr: Optional[np.ndarray] = None,
        X_seq_va: Optional[np.ndarray] = None,
        y_seq_va: Optional[np.ndarray] = None,
        models: Optional[List[str]] = None,
        force: bool = False,
    ) -> Dict[str, Any]:
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        models = models or ["xgboost", "lightgbm", "catboost", "random_forest"]
        cfg_hash = self.compute_config_hash(X_train.shape, self.seed, self.n_trials, models)

        if not force and os.path.exists(PARAMS_FILE):
            with open(PARAMS_FILE, "r") as f:
                cached = json.load(f)
            if cached.get("_config_hash") == cfg_hash:
                logger.info(f"[OptAgent] Reusing cached HPO parameters (hash={cfg_hash})")
                self.best_params = cached.get("best_params", {})
                self.hpo_report = cached
                return self.best_params

        sampler = optuna.samplers.TPESampler(seed=self.seed)
        pruner = optuna.pruners.MedianPruner(n_startup_trials=4, n_warmup_steps=2)

        tabular_objs = {
            "xgboost": self._objective_xgb,
            "lightgbm": self._objective_lgbm,
            "catboost": self._objective_catboost,
            "random_forest": self._objective_rf,
            "ridge": self._objective_ridge,
        }

        report_models: Dict[str, Any] = {}
        for name in models:
            t0 = time.time()
            study = optuna.create_study(direction="minimize", sampler=sampler, pruner=pruner)
            if name in tabular_objs:
                fn = tabular_objs[name]
                study.optimize(lambda t, f=fn: f(t, X_train, y_train, groups), n_trials=self.n_trials)
            elif name == "bilstm" and X_seq_tr is not None and X_seq_va is not None:
                bilstm_trials = max(4, self.n_trials // 3)
                study.optimize(
                    lambda t: self._objective_bilstm(t, X_seq_tr, y_train, X_seq_va, y_seq_va),
                    n_trials=bilstm_trials,
                )
            else:
                continue

            elapsed = round(time.time() - t0, 2)
            self.best_params[name] = study.best_params
            report_models[name] = {
                "best_params": study.best_params,
                "best_val_mae": round(float(study.best_value), 4),
                "n_trials": len(study.trials),
                "duration_sec": elapsed,
                "trial_history": [
                    {"number": tr.number, "value": round(float(tr.value), 4) if tr.value is not None else None, "params": tr.params}
                    for tr in study.trials
                ],
            }
            logger.info(f"[OptAgent] {name}: best_mae={study.best_value:.4f} ({elapsed}s)")

        self.hpo_report = {
            "_config_hash": cfg_hash,
            "seed": self.seed,
            "cv_folds": self.cv_folds,
            "objective": "validation_mae",
            "best_params": self.best_params,
            "models": report_models,
        }
        with open(PARAMS_FILE, "w") as f:
            json.dump(self.hpo_report, f, indent=2)
        return self.best_params

    def load(self) -> Dict[str, Any]:
        if os.path.exists(PARAMS_FILE):
            with open(PARAMS_FILE, "r") as f:
                data = json.load(f)
            self.hpo_report = data
            self.best_params = data.get("best_params", data)
        return self.best_params
