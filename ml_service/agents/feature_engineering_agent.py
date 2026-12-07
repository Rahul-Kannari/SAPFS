"""
Agent 1 — Feature Engineering Agent (Leakage-Free v3)
Handles: causal per-student feature extraction, fold-safe KNN imputation,
         fold-safe StandardScaler normalization, persistence, and
         1-to-1 causally aligned temporal sequence generation.
"""
import numpy as np
import pandas as pd
import joblib
import os
import time
import logging
from typing import Dict, List, Tuple, Optional, Any
from sklearn.preprocessing import StandardScaler
from sklearn.impute import KNNImputer

logger = logging.getLogger(__name__)
MODELS_DIR = os.path.join(os.path.dirname(__file__), "../models")
os.makedirs(MODELS_DIR, exist_ok=True)

FEATURE_GROUPS: Dict[str, List[str]] = {
    "academic": [
        "prev_sgpa",
        "prev_cgpa",
        "avg_assignment_score",
        "avg_internal_marks",
        "avg_lab_score",
        "avg_quiz_score",
    ],
    "behavioral": [
        "lms_login_frequency",
        "daily_learning_time_mins",
        "assignment_submission_delay",
        "online_course_completion_pct",
        "study_hours_per_week",
    ],
    "engagement": [
        "club_participation",
        "hackathon_count",
        "sports_activities",
        "workshop_attendance",
        "technical_event_count",
    ],
    "timeseries": [
        "sgpa",
        "cgpa",
        "attendance_pct",
        "assignment_rate",
        "credit_completion_rate",
        "backlogs",
    ],
}

ENGINEERED_FEATURES: List[str] = [
    "engagement_score",
    "learning_intensity",
    "academic_health",
    "digital_engagement",
    "submission_discipline",
    "performance_delta",
    "sgpa_roll3_mean",
    "sgpa_volatility",
    "attendance_trend",
]

ALL_FEATURES: List[str] = (
    FEATURE_GROUPS["academic"]
    + FEATURE_GROUPS["behavioral"]
    + FEATURE_GROUPS["engagement"]
    + FEATURE_GROUPS["timeseries"]
)

CANONICAL_FEATURES: List[str] = ALL_FEATURES + ENGINEERED_FEATURES  # Exact 31 features


class FeatureEngineeringAgent:
    """Leakage-free, causal multi-stage feature engineering pipeline agent."""

    def __init__(self, active_features: Optional[List[str]] = None):
        self.scaler = StandardScaler()
        self.imputer = KNNImputer(n_neighbors=5)
        self.active_features: List[str] = list(active_features) if active_features else list(CANONICAL_FEATURES)
        self.fitted_features: List[str] = []
        self.feature_stats: Dict[str, Any] = {}
        self.is_fitted = False

    @staticmethod
    def _normalize_input_aliases(df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        if "backlogs" not in df.columns and "backlog_count" in df.columns:
            df["backlogs"] = df["backlog_count"]
        if "cgpa" not in df.columns and "prev_cgpa" in df.columns:
            df["cgpa"] = df["prev_cgpa"]
        if "sgpa" not in df.columns and "prev_sgpa" in df.columns:
            df["sgpa"] = df["prev_sgpa"]
        for c in ALL_FEATURES:
            if c not in df.columns:
                df[c] = np.nan
        return df

    # ── Stage 1: Temporally Non-Anticipatory Per-Student Feature Extraction ──
    def extract_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        Compute temporally non-anticipatory predictors using ONLY observations
        recorded at or prior to cutoff t (not claimed as structural causal effects).
        Preserves exact input row ordering.
        """
        df = self._normalize_input_aliases(df)
        orig_index = df.index

        # Engagement composite score
        eng_weights = {
            "club_participation": 0.2,
            "hackathon_count": 0.3,
            "sports_activities": 0.1,
            "workshop_attendance": 0.2,
            "technical_event_count": 0.2,
        }
        df["engagement_score"] = sum(
            df[c].fillna(0.0) * w for c, w in eng_weights.items()
        )

        # Behavioral learning intensity (safe against missing)
        study_h = df["study_hours_per_week"].fillna(0.0)
        learn_m = df["daily_learning_time_mins"].fillna(0.0)
        df["learning_intensity"] = study_h * 0.6 + (learn_m / 60.0) * 0.4

        # Academic health index [0, 1]
        cgpa_safe = df["cgpa"].fillna(df["sgpa"].fillna(5.0))
        backlogs_safe = df["backlogs"].fillna(0.0)
        df["academic_health"] = ((cgpa_safe * 10.0 - backlogs_safe * 5.0).clip(0.0, 100.0)) / 100.0

        # Digital engagement composite
        lms_safe = df["lms_login_frequency"].fillna(0.0)
        occ_safe = df["online_course_completion_pct"].fillna(0.0)
        df["digital_engagement"] = lms_safe * 0.5 + (occ_safe / 100.0) * 0.5

        # Submission discipline (division-by-zero safe)
        delay_safe = df["assignment_submission_delay"].fillna(0.0).clip(lower=0.0)
        df["submission_discipline"] = 1.0 / (1.0 + delay_safe)

        # Performance delta (sgpa_t - sgpa_{t-1}); 0 when prev_sgpa missing (t=1)
        df["performance_delta"] = np.where(
            df["prev_sgpa"].notna() & df["sgpa"].notna(),
            df["sgpa"] - df["prev_sgpa"],
            0.0,
        )

        # Causal rolling/expanding historical stats within student_id up to t
        if "student_id" in df.columns and "semester" in df.columns:
            df["_orig_pos"] = np.arange(len(df))
            sorted_df = df.sort_values(["student_id", "semester"]).copy()
            grp_sgpa = sorted_df.groupby("student_id")["sgpa"]
            sorted_df["sgpa_roll3_mean"] = grp_sgpa.transform(lambda s: s.rolling(3, min_periods=1).mean())
            sorted_df["sgpa_volatility"] = grp_sgpa.transform(lambda s: s.expanding(min_periods=1).std().fillna(0.0))
            sorted_df["attendance_trend"] = sorted_df.groupby("student_id")["attendance_pct"].transform(
                lambda s: s.diff().fillna(0.0)
            )
            restored = sorted_df.sort_values("_orig_pos").drop(columns=["_orig_pos"])
            restored.index = orig_index
            return restored
        else:
            df["sgpa_roll3_mean"] = df["sgpa"].fillna(0.0)
            df["sgpa_volatility"] = 0.0
            df["attendance_trend"] = 0.0
            return df

    # ── Stage 2: Fold-Safe Missing Value Imputation ─────────
    def handle_missing_values(
        self, df: pd.DataFrame, fit: bool = True, feature_cols: Optional[List[str]] = None
    ) -> pd.DataFrame:
        df = df.copy()
        cols = feature_cols or self.fitted_features or self.active_features

        zero_fill_cols = [
            "backlogs", "hackathon_count", "club_participation",
            "sports_activities", "workshop_attendance", "technical_event_count",
            "performance_delta", "sgpa_volatility", "attendance_trend",
        ]
        for c in zero_fill_cols:
            if c in df.columns:
                df[c] = df[c].fillna(0.0)

        num_cols = [c for c in cols if c in df.columns]
        if num_cols:
            if fit:
                df[num_cols] = self.imputer.fit_transform(df[num_cols])
            else:
                if not hasattr(self.imputer, "n_features_in_"):
                    raise RuntimeError("FeatureEngineeringAgent imputer must be fitted before calling transform/fit=False.")
                df[num_cols] = self.imputer.transform(df[num_cols])

        return df

    # ── Stage 3: Fold-Safe StandardScaler Normalization ─────
    def normalize(
        self, df: pd.DataFrame, fit: bool = True, feature_cols: Optional[List[str]] = None
    ) -> pd.DataFrame:
        df = df.copy()
        cols = feature_cols or self.fitted_features or self.active_features
        num_cols = [c for c in cols if c in df.columns]
        if not num_cols:
            return df
        if fit:
            df[num_cols] = self.scaler.fit_transform(df[num_cols])
        else:
            if not hasattr(self.scaler, "mean_"):
                raise RuntimeError("FeatureEngineeringAgent scaler must be fitted before calling transform/fit=False.")
            df[num_cols] = self.scaler.transform(df[num_cols])
        return df

    # ── Stage 4: 1-to-1 Aligned Causal Sequence Construction ─
    def generate_sequences(
        self,
        df: pd.DataFrame,
        seq_len: int = 4,
        feature_cols: Optional[List[str]] = None,
        target_col: str = "next_sgpa",
        student_col: str = "student_id",
        sort_col: str = "semester",
        pad_short_histories: bool = True,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Build causal sequence tensors X_seq of shape (N, seq_len, n_features) aligned
        1-to-1 with input df rows.
        For row at semester t, window is [max(1, t - seq_len + 1) .. t], left zero-padded
        if history length < seq_len when pad_short_histories=True.
        Target y is target_col at semester t (which is SGPA at t+1).
        """
        X_seq, y_seq, _ = self.generate_sequences_with_meta(
            df=df,
            seq_len=seq_len,
            feature_cols=feature_cols,
            target_col=target_col,
            student_col=student_col,
            sort_col=sort_col,
            pad_short_histories=pad_short_histories,
        )
        return X_seq, y_seq

    def generate_sequences_with_meta(
        self,
        df: pd.DataFrame,
        seq_len: int = 4,
        feature_cols: Optional[List[str]] = None,
        target_col: str = "next_sgpa",
        student_col: str = "student_id",
        sort_col: str = "semester",
        pad_short_histories: bool = True,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Returns (X_seq, y_seq, history_lengths) aligned in the exact input df row order."""
        cols = feature_cols or self.fitted_features or self.active_features
        n_rows = len(df)
        n_feats = len(cols)

        if pad_short_histories:
            X_out = np.zeros((n_rows, seq_len, n_feats), dtype=np.float32)
            y_out = np.zeros(n_rows, dtype=np.float32) if target_col in df.columns else np.array([], dtype=np.float32)
            hist_lens = np.zeros(n_rows, dtype=np.int32)

            work = df.copy()
            work["_pos"] = np.arange(n_rows)

            for _, grp in work.groupby(student_col, sort=False):
                grp = grp.sort_values(sort_col)
                feats = grp[cols].values.astype(np.float32)
                positions = grp["_pos"].values
                tgts = grp[target_col].values.astype(np.float32) if target_col in grp.columns else None

                for i in range(len(grp)):
                    start = max(0, i - seq_len + 1)
                    window = feats[start : i + 1]
                    w_len = len(window)
                    orig_idx = positions[i]
                    X_out[orig_idx, seq_len - w_len : seq_len, :] = window
                    hist_lens[orig_idx] = w_len
                    if tgts is not None:
                        y_out[orig_idx] = tgts[i]
            return X_out, y_out, hist_lens

        # Unpadded mature windows only (history length >= seq_len)
        seqs, tgts_list, lens_list = [], [], []
        work = df.copy()
        work["_pos"] = np.arange(n_rows)
        records_order = []
        for _, grp in work.groupby(student_col, sort=False):
            grp = grp.sort_values(sort_col)
            feats = grp[cols].values.astype(np.float32)
            positions = grp["_pos"].values
            tgts = grp[target_col].values.astype(np.float32) if target_col in grp.columns else None
            for i in range(seq_len - 1, len(grp)):
                seqs.append(feats[i - seq_len + 1 : i + 1])
                lens_list.append(seq_len)
                records_order.append(positions[i])
                if tgts is not None:
                    tgts_list.append(tgts[i])

        if not seqs:
            return np.zeros((0, seq_len, n_feats), dtype=np.float32), np.array([], dtype=np.float32), np.array([], dtype=np.int32)

        order = np.argsort(records_order)
        X_arr = np.array(seqs, dtype=np.float32)[order]
        y_arr = np.array(tgts_list, dtype=np.float32)[order] if tgts_list else np.array([], dtype=np.float32)
        h_arr = np.array(lens_list, dtype=np.int32)[order]
        return X_arr, y_arr, h_arr

    # ── Main Pipeline Entry ──────────────────────────────────
    def run(
        self,
        raw_df: pd.DataFrame,
        fit: bool = True,
        generate_seqs: bool = False,
        seq_len: int = 4,
    ) -> Dict[str, Any]:
        t0 = time.time()
        df_ext = self.extract_features(raw_df)
        cols = [c for c in self.active_features if c in df_ext.columns]
        if fit:
            self.fitted_features = list(cols)
        else:
            cols = list(self.fitted_features or cols)

        df_imp = self.handle_missing_values(df_ext, fit=fit, feature_cols=cols)
        df_norm = self.normalize(df_imp, fit=fit, feature_cols=cols)

        if fit:
            self.is_fitted = True

        result: Dict[str, Any] = {
            "features_df": df_norm,
            "feature_names": list(cols),
            "status": "ok",
        }
        if generate_seqs and "student_id" in df_norm.columns:
            X_seq, y_seq, hist_lens = self.generate_sequences_with_meta(
                df_norm, seq_len=seq_len, feature_cols=cols
            )
            result["X_sequences"] = X_seq
            result["y_targets"] = y_seq
            result["history_lengths"] = hist_lens

        result["duration_ms"] = int((time.time() - t0) * 1000)
        return result

    def transform(self, raw_df: pd.DataFrame, generate_seqs: bool = False, seq_len: int = 4) -> Dict[str, Any]:
        return self.run(raw_df, fit=False, generate_seqs=generate_seqs, seq_len=seq_len)

    def save(self, path: Optional[str] = None) -> str:
        path = path or os.path.join(MODELS_DIR, "fe_pipeline_v3.pkl")
        joblib.dump(
            {
                "scaler": self.scaler,
                "imputer": self.imputer,
                "active_features": self.active_features,
                "fitted_features": self.fitted_features,
                "is_fitted": self.is_fitted,
                "version": "v3.0",
            },
            path,
        )
        return path

    def load(self, path: Optional[str] = None):
        path = path or os.path.join(MODELS_DIR, "fe_pipeline_v3.pkl")
        if os.path.exists(path):
            state = joblib.load(path)
            self.scaler = state["scaler"]
            self.imputer = state["imputer"]
            self.active_features = state["active_features"]
            self.fitted_features = state["fitted_features"]
            self.is_fitted = state.get("is_fitted", True)
        return self

    def get_feature_summary(self, df: pd.DataFrame) -> Dict[str, Any]:
        return {
            "total_features": len(self.fitted_features or self.active_features),
            "missing_values": int(df[[c for c in self.active_features if c in df.columns]].isnull().sum().sum()),
            "feature_groups": FEATURE_GROUPS,
            "engineered_features": ENGINEERED_FEATURES,
        }
