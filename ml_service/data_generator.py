"""
SAPFS — Longitudinal Dataset Generator & Provenance Module
Provides:
  1. generate_legacy_dataset(): Exact reproduction of original generator (for audit comparison).
  2. generate_realistic_longitudinal_dataset(): Non-stationary, realistic academic benchmark
     with causal prev_cgpa, time-varying effort, semester difficulty, academic shocks,
     and irreducible future-semester uncertainty (no target leakage).
  3. generate_sensitivity_scenario(): Controlled noise/missingness/shift scenarios
     kept strictly separate from the clean benchmark.
"""
import numpy as np
import pandas as pd
from typing import Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

# Semester difficulty offsets (e.g., Sem 3 & 5 core engineering courses are harder)
SEMESTER_DIFFICULTY = {
    1: 0.10,
    2: 0.05,
    3: -0.25,
    4: -0.10,
    5: -0.30,
    6: -0.05,
    7: 0.15,
    8: 0.25,
}


def generate_legacy_dataset(n_students: int = 2000, seed: int = 42) -> pd.DataFrame:
    """
    Exact reproduction of the original train_ensemble.py synthetic generator.
    Retained solely for audit reproducibility and comparison (over-deterministic sigma=0.12).
    """
    rng = np.random.RandomState(seed)
    records = []

    for sid in range(n_students):
        ability = rng.beta(5, 3)
        diligence = rng.beta(4, 4)
        engagement = rng.beta(3, 3)
        lms_habit = rng.beta(4, 2)

        prev_sgpa_val = None
        cumulative_sgpa = 0.0

        for sem in range(1, 9):
            att = float(np.clip(lms_habit * 90 + rng.normal(0, 5), 30, 100))
            base_sgpa = ability * 5 + diligence * 3 + (att / 100) * 1.5
            if prev_sgpa_val is not None:
                sgpa = float(np.clip(0.7 * base_sgpa + 0.3 * prev_sgpa_val + rng.normal(0, 0.12), 0, 10))
            else:
                sgpa = float(np.clip(base_sgpa + rng.normal(0, 0.12), 0, 10))

            cumulative_sgpa = (cumulative_sgpa * (sem - 1) + sgpa) / sem
            backlogs = int(
                rng.choice([0, 0, 0, 1, 2, 3], p=[0.55, 0.15, 0.1, 0.1, 0.06, 0.04])
                if diligence < 0.5
                else rng.choice([0, 0, 0, 1], p=[0.8, 0.1, 0.06, 0.04])
            )
            assign_total = int(rng.randint(8, 16))
            assign_done = int(np.clip(assign_total * (diligence + rng.normal(0, 0.1)), 0, assign_total))
            credits_att = int(rng.choice([18, 20, 21, 22]))
            credits_earn = int(min(credits_att, max(0, credits_att - backlogs * 2)))
            delay = float(np.clip(rng.exponential(1.5) if diligence < 0.5 else rng.exponential(0.4), 0, 7))

            records.append({
                "student_id": sid,
                "semester": sem,
                "sgpa": round(sgpa, 2),
                "cgpa": round(cumulative_sgpa, 2),
                "attendance_pct": round(att, 2),
                "assignment_rate": round(assign_done / max(assign_total, 1), 4),
                "assignments_total": assign_total,
                "assignments_completed": assign_done,
                "credits_attempted": credits_att,
                "credits_earned": credits_earn,
                "backlogs": backlogs,
                "credit_completion_rate": round(credits_earn / max(credits_att, 1), 4),
                "prev_sgpa": round(prev_sgpa_val, 2) if prev_sgpa_val is not None else round(sgpa, 2),
                "prev_cgpa": round(cumulative_sgpa, 2),
                "backlog_count": backlogs,
                "avg_assignment_score": round(50 + diligence * 45 + rng.normal(0, 3), 2),
                "avg_internal_marks": round(45 + ability * 40 + rng.normal(0, 4), 2),
                "avg_lab_score": round(55 + diligence * 35 + rng.normal(0, 3), 2),
                "avg_quiz_score": round(40 + ability * 50 + rng.normal(0, 5), 2),
                "lms_login_frequency": int(max(0, lms_habit * 20 + rng.normal(0, 2))),
                "daily_learning_time_mins": int(max(0, diligence * 120 + rng.normal(0, 12))),
                "assignment_submission_delay": round(delay, 2),
                "online_course_completion_pct": round(engagement * 80 + rng.normal(0, 6), 2),
                "study_hours_per_week": round(max(0, diligence * 30 + rng.normal(0, 3)), 2),
                "club_participation": int(rng.poisson(engagement * 2)),
                "hackathon_count": int(rng.poisson(engagement * 1.5)),
                "sports_activities": int(rng.poisson(0.8)),
                "workshop_attendance": int(rng.poisson(engagement * 2.5)),
                "technical_event_count": int(rng.poisson(engagement * 3)),
            })
            prev_sgpa_val = sgpa

    df = pd.DataFrame(records).sort_values(["student_id", "semester"]).reset_index(drop=True)
    df["next_sgpa"] = df.groupby("student_id")["sgpa"].shift(-1)
    df = df.dropna(subset=["next_sgpa"]).reset_index(drop=True)
    return df


def generate_realistic_longitudinal_dataset(
    n_students: int = 2000,
    n_semesters: int = 8,
    seed: int = 42,
    sgpa_noise_std: float = 0.45,
    shock_prob: float = 0.12,
    shock_std: float = 0.70,
    effort_drift_std: float = 0.09,
    attendance_shock_shift: float = 0.0,
    assignment_shock_shift: float = 0.0,
) -> pd.DataFrame:
    """
    Generate realistic non-stationary longitudinal student academic trajectories.
    Key design principles:
      - Strictly causal state evolution: observables at semester t depend only on <= t.
      - prev_cgpa is cumulative GPA over semesters 1..t-1 (NaN at t=1); cgpa covers 1..t.
      - Non-stationary AR(1) effort, stochastic academic shocks, semester difficulty, and
        carry-over backlog drag create realistic irreducible uncertainty in t+1.
      - Zero target-derived leakage into features.
    """
    rng = np.random.RandomState(seed)
    records = []

    for sid in range(n_students):
        base_ability = rng.beta(4.5, 3.2)         # Latent academic aptitude ~ [0, 1]
        effort = rng.beta(3.8, 3.8)               # Time-varying diligence
        engagement = rng.beta(3.0, 3.2)           # Co-curricular inclination
        lms_habit = rng.beta(3.5, 2.2)            # Digital study regularity

        prev_sgpa_val: Optional[float] = None
        prev_cgpa_val: Optional[float] = None
        sgpa_history = []
        cum_backlogs = 0

        for sem in range(1, n_semesters + 1):
            # Evolve behavioral state (non-stationary AR(1) random walk)
            effort = float(np.clip(0.82 * effort + 0.18 * rng.beta(3.5, 3.5) + rng.normal(0, effort_drift_std), 0.08, 0.98))
            lms_habit = float(np.clip(0.85 * lms_habit + 0.15 * rng.beta(3.5, 2.5) + rng.normal(0, 0.06), 0.10, 0.98))
            engagement = float(np.clip(0.85 * engagement + 0.15 * rng.beta(3.0, 3.0) + rng.normal(0, 0.05), 0.05, 0.98))

            # Attendance and assignment behavior in semester t
            att = float(np.clip(42.0 + lms_habit * 52.0 + effort * 8.0 + attendance_shock_shift + rng.normal(0, 7.5), 25.0, 100.0))
            assign_total = int(rng.randint(8, 16))
            raw_assign_prob = float(np.clip(0.25 + 0.72 * effort + (assignment_shock_shift / 100.0) + rng.normal(0, 0.10), 0.05, 1.0))
            assign_done = int(np.clip(round(assign_total * raw_assign_prob), 0, assign_total))
            assign_rate = assign_done / max(assign_total, 1)

            # Nonlinear behavioral/attendance threshold penalty (e.g., <75% attendance penalty)
            att_effect = (att - 75.0) * 0.025 if att >= 75.0 else (att - 75.0) * 0.045
            assign_effect = (assign_rate - 0.70) * 1.10
            backlog_drag = -0.15 * min(cum_backlogs, 4)
            sem_diff = SEMESTER_DIFFICULTY.get(sem, 0.0)

            # Unpredictable stochastic semester shock (illness, family event, recovery)
            shock = float(rng.normal(-0.20, shock_std)) if rng.rand() < shock_prob else 0.0

            # Fundamental semester latent performance + momentum from t-1
            fundamental = (
                4.25
                + base_ability * 3.1
                + effort * 2.1
                + 0.35 * np.tanh((lms_habit - 0.5) * 2.0)
                + att_effect
                + assign_effect
                + backlog_drag
                + sem_diff
            )

            if prev_sgpa_val is not None:
                # 55% current drivers + 45% momentum + stochastic shock + exam noise
                sgpa_raw = 0.55 * fundamental + 0.45 * prev_sgpa_val + shock + rng.normal(0, sgpa_noise_std)
            else:
                sgpa_raw = fundamental + shock + rng.normal(0, sgpa_noise_std)

            sgpa = float(np.clip(round(sgpa_raw, 2), 0.0, 10.0))
            sgpa_history.append(sgpa)
            cgpa_now = float(round(np.mean(sgpa_history), 2))

            # Current semester backlogs reflect realized semester performance
            expected_fail_rate = float(np.clip(1.0 / (1.0 + np.exp((sgpa - 5.2) * 1.9)), 0.01, 0.75))
            n_courses = 6
            backlogs = int(rng.binomial(n_courses, expected_fail_rate))
            credits_att = int(rng.choice([18, 20, 21, 22]))
            credits_earn = int(max(0, credits_att - backlogs * 3))
            cum_backlogs = max(0, cum_backlogs + backlogs - (1 if (cum_backlogs > 0 and sgpa >= 6.5 and rng.rand() < 0.6) else 0))

            delay = float(np.clip(rng.exponential(2.2 * (1.1 - effort)), 0.0, 7.0))

            # Assessment marks at semester t reflect realized semester t performance + noise
            perf_norm = sgpa / 10.0
            avg_assign_score = float(np.clip(35 + 60 * (0.5 * perf_norm + 0.5 * effort) + rng.normal(0, 6.5), 10, 100))
            avg_internal = float(np.clip(30 + 65 * (0.6 * perf_norm + 0.4 * base_ability) + rng.normal(0, 7.0), 10, 100))
            avg_lab = float(np.clip(40 + 55 * (0.5 * perf_norm + 0.5 * effort) + rng.normal(0, 6.0), 15, 100))
            avg_quiz = float(np.clip(28 + 65 * (0.65 * perf_norm + 0.35 * base_ability) + rng.normal(0, 8.0), 5, 100))

            records.append({
                "student_id": sid,
                "semester": sem,
                # Strictly causal history fields (NaN at sem 1 -> handled by fold imputer)
                "prev_sgpa": round(prev_sgpa_val, 2) if prev_sgpa_val is not None else np.nan,
                "prev_cgpa": round(prev_cgpa_val, 2) if prev_cgpa_val is not None else np.nan,
                # Observables at cutoff semester t
                "sgpa": sgpa,
                "cgpa": cgpa_now,
                "attendance_pct": round(att, 2),
                "assignment_rate": round(assign_rate, 4),
                "assignments_total": assign_total,
                "assignments_completed": assign_done,
                "credits_attempted": credits_att,
                "credits_earned": credits_earn,
                "backlogs": backlogs,
                "credit_completion_rate": round(credits_earn / max(credits_att, 1), 4),
                "avg_assignment_score": round(avg_assign_score, 2),
                "avg_internal_marks": round(avg_internal, 2),
                "avg_lab_score": round(avg_lab, 2),
                "avg_quiz_score": round(avg_quiz, 2),
                # Behavioral
                "lms_login_frequency": int(np.clip(round(lms_habit * 24 + rng.normal(0, 3.0)), 0, 35)),
                "daily_learning_time_mins": int(np.clip(round(effort * 140 + rng.normal(0, 18.0)), 10, 240)),
                "assignment_submission_delay": round(delay, 2),
                "online_course_completion_pct": round(float(np.clip(engagement * 85 + rng.normal(0, 10.0), 0, 100)), 2),
                "study_hours_per_week": round(float(np.clip(effort * 32 + rng.normal(0, 4.0), 1.0, 45.0)), 2),
                # Engagement
                "club_participation": int(rng.poisson(engagement * 2.0)),
                "hackathon_count": int(rng.poisson(engagement * 1.4)),
                "sports_activities": int(rng.poisson(0.9)),
                "workshop_attendance": int(rng.poisson(engagement * 2.2)),
                "technical_event_count": int(rng.poisson(engagement * 2.5)),
            })

            prev_sgpa_val = sgpa
            prev_cgpa_val = cgpa_now

    df = pd.DataFrame(records).sort_values(["student_id", "semester"]).reset_index(drop=True)
    # Next-semester target (semester t+1 SGPA); semester 8 dropped because t=9 is unobserved
    df["next_sgpa"] = df.groupby("student_id")["sgpa"].shift(-1)
    df = df.dropna(subset=["next_sgpa"]).reset_index(drop=True)
    return df


def inject_controlled_missingness(df: pd.DataFrame, missing_rate: float, feature_cols: list, seed: int = 42) -> pd.DataFrame:
    """Inject controlled MCAR missingness into feature columns for robustness testing (keeps targets untouched)."""
    if missing_rate <= 0:
        return df.copy()
    rng = np.random.RandomState(seed)
    out = df.copy()
    for col in feature_cols:
        if col in out.columns and col not in {"student_id", "semester", "next_sgpa"}:
            mask = rng.rand(len(out)) < missing_rate
            out.loc[mask, col] = np.nan
    return out


def inject_measurement_noise(df: pd.DataFrame, noise_level: float, feature_cols: list, seed: int = 42) -> pd.DataFrame:
    """Inject Gaussian measurement noise scaled by column std into numeric features."""
    if noise_level <= 0:
        return df.copy()
    rng = np.random.RandomState(seed)
    out = df.copy()
    for col in feature_cols:
        if col in out.columns and col not in {"student_id", "semester", "next_sgpa"}:
            std = float(out[col].std(skipna=True) or 1.0)
            out[col] = out[col].astype(float) + rng.normal(0, noise_level * std, size=len(out))
    return out
