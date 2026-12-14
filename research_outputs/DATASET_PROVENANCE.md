# Dataset Provenance & Auditing Report (Phase 2)

## 1. Public Kaggle Dataset (`student_performance_dataset.csv`)

- **Title:** Student Learning Performance Dataset
- **Source URL:** `https://www.kaggle.com/datasets/freshersstaff/student-learning-performance-dataset`
- **Author / Uploader:** `freshersstaff` (Kaggle)
- **License:** CC0: Public Domain
- **Dimensions:** `2,000` records × `10` attributes
- **Missing Values:** `0` across all 10 columns
- **Duplicate Records:** `0` exact row duplicates (both with and without `Student_ID`)
- **Attributes & Types:**
  - `Student_ID` (`int64`, 1–2000)
  - `Age` (`int64`, 17–24)
  - `Gender` (`str`, Female/Male)
  - `Attendance_Rate` (`float64`, 40–100%)
  - `Prior_GPA` (`float64`, 1.0–4.0 scale)
  - `LMS_Logins` (`int64`)
  - `Study_Hours_Per_Week` (`float64`)
  - `Assignment_Submission_Rate` (`float64`, 30–100%)
  - `Engagement_Score` (`float64`, 0–100)
  - `Final_Academic_Performance` (`str`, Target: `Medium`=923 [46.15%], `High`=705 [35.25%], `Low`=372 [18.60%])
- **Permitted Research Usage:** Open public domain (CC0) for educational data mining and UI demonstration.
- **Critical Empirical Finding (Null Predictive Signal):**
  - Pearson correlation with encoded target (`Low=0, Medium=1, High=2`) is near zero across every feature (`max |r| = 0.0108`).
  - 5-fold stratified CV accuracy: Majority Class Baseline = `46.15%`, Logistic Regression = `46.00%`, Random Forest = `42.15%`.
  - Earlier `ml_training/train_models.py` mapped `{High:3.8, Medium:3.0, Low:2.0}` and achieved test $R^2 = -0.251$ (`backend/ml_models/model_metrics.json`), proving this dataset is an uncorrelated synthetic draw unsuitable for longitudinal GPA forecasting research. It is retained strictly for frontend/database UI demonstration records and is **never represented as real institutional student data**.

---

## 2. Longitudinal Synthetic Benchmarks

### 2.1 Legacy Generator (`ml_service/train_ensemble.py` / `data_generator.py::generate_legacy_dataset`)
- **Dimensions:** `2,000` synthetic students × `8` semesters = `16,000` raw records → `14,000` next-semester forecasting pairs (`seed=42`).
- **Over-Determinism Diagnosis:** Each student was assigned fixed latent scalars (`ability ~ Beta(5,3)`, `diligence ~ Beta(4,4)`, `lms_habit ~ Beta(4,2)`) with low observation noise ($\sigma = 0.12$). Assessment features (`avg_internal_marks`, `avg_assignment_score`, `avg_quiz_score`) linearly exposed those fixed latent traits, while `prev_cgpa` duplicated `cgpa`. Even after removing preprocessing leakage and enforcing student-level splits, XGBoost achieved an unrealistically high `MAE = 0.1205, R² = 0.9780` due to this generator simplicity.

### 2.2 Legacy Demo CSV (`ml_training/data/sample_dataset.csv`)
- **Dimensions:** `1,600` rows (`200` students × `8` semesters).
- **Defects Found:** `511` rows have `assignments_completed > assignments_total`, `299` rows have `credits_earned > credits_attempted`, and `cgpa` increments mechanically by `+0.03`/semester. Excluded from all model training and evaluation.

### 2.3 Corrected Non-Stationary Benchmark (`SAPFS-Longitudinal-v3`)
- **Generator:** `ml_service/data_generator.py::generate_realistic_longitudinal_dataset` (`n_students=2000`, `8` semesters → `14,000` causal transitions $t \to t+1$, `seed=42`; multi-seed runs also use `123, 2026, 2027, 3407`).
- **Mathematical Assumptions & Parameters:**
  - Time-varying AR(1) effort, LMS regularity, and engagement drift (`effort_drift_std=0.09`).
  - Semester-level curriculum difficulty offsets $\delta_t \in [-0.30, +0.25]$.
  - Nonlinear attendance threshold penalty ($<75\%$ penalty slope `0.045` vs `0.025`), cumulative backlog drag (`-0.15 * min(cum_backlogs, 4)`), and unobservable future stochastic shocks (`shock_prob=0.12, shock_std=0.70`) + assessment noise (`sgpa_noise_std=0.45`).
  - Cohort outcome statistics (`seed=42`): $\text{Mean}(\text{next\_sgpa}) = 6.80 \pm 1.10$, At-Risk prevalence ($\text{SGPA}_{t+1} < 6.0$) = `23.16%`.
- **Controlled Sensitivity Scenarios:** Separate perturbations (`5/10/20%` MCAR missingness, `0.10/0.25/0.50` measurement noise, `-15%` attendance shift, `-20%` assignment shift, high-uncertainty DGP $\sigma=0.65$) are evaluated strictly separately without altering the clean benchmark.

---

## 3. Independent Real-World Validation Dataset: UCI Student Performance

- **Title:** Student Performance Dataset (Mathematics & Portuguese)
- **Citation:** P. Cortez and A. Silva, *"Using Data Mining to Predict Secondary School Student Performance,"* Proc. 5th FUture BUsiness TEChnology Conference (FUBUTEC 2008), pp. 5–12, Porto, Portugal.
- **Repository URL:** `https://archive.ics.uci.edu/dataset/320/student+performance` (UCI #320, CC BY 4.0)
- **Files:** `student-mat.csv` (`395` students, `33` attributes, `0` missing, `G3` mean `10.42 ± 4.58`, pass rate `67.1%`) and `student-por.csv` (`649` students, `33` attributes, `0` missing, `G3` mean `11.91 ± 3.23`, pass rate `84.6%`).
- **Task Adaptation:** Reported separately on the native `0–20` Portuguese grading scale (`At-risk: G3 < 10`) under two explicit settings: (i) Sequential (`G1, G2 + behavioral/school -> G3`) and (ii) Early-Warning (without `G1, G2`).

---

## 4. Complete Lineage Trace, Entity Counts & Backend Feature Compatibility

1. **Entity Granularity Distinction:**
   - **Unique Students vs. Records vs. Transitions:** `student_performance_dataset.csv` has **`2,000` unique students / `2,000` single-snapshot rows** (`sapfs_db`: `2,002` `students` rows and `2,000` `student_performance_timeseries` rows). `SAPFS-Longitudinal-v3` simulates **`2,000` unique students** across `8` semesters = `16,000` semester rows -> **`14,000` causal transitions** (`9,793` train / `2,100` calibration / `2,107` test transitions spanning **`301` unique test students**). `OULAD (UCI #349)` spans **`28,785` unique students** across **`32,593` student-module enrollments** (`N_test = 4,838` Week 8 student-disjoint; `N_test = 17,102` `2013->2014` chronological shift).
2. **Backend-to-v3 Operational Bridge (`backend/app/api/v2/endpoints/agents.py::prepare_student_orchestrator_inputs`):**
   - Resolves the grading scale discrepancy where `import_csv.py` imported `student_performance_dataset.csv`'s `Prior_GPA` (`1.0–4.0`) verbatim into `students.cgpa` (`4.0`-scale rows identified via `final_academic_performance IS NOT NULL`) while v3 models expect `0–10` SGPA (`x 2.5` normalized explicitly with `input_gpa_scale="4.0"` + `predicted_gpa_4pt` surfaced).
   - Converts imported cumulative `LMS_Logins` (`5–299`, mean `151.3`) cleanly to weekly `lms_login_frequency` (`lms / 12.0`, domain `[0, 35]`), prevents `+40 sigma` Z-score saturation, merges optional DB `StudentAcademicFeatures`/`Behavioral`/`Engagement` rows, and relies on persisted `fe_pipeline_v3.pkl` (`KNNImputer` + `StandardScaler`) in exact canonical 31-feature order.
3. **Readiness Separation Constraint:**
   - Intentionally keeping `~2,000` base-paper records in `sapfs_db` without inflating fake rows preserves dataset integrity. Outcomes on these `2,000` DB records verify **genuine trained-model inference wiring**, whereas predictive accuracy relies on `SAPFS-Longitudinal-v3`, `OULAD`, and `UCI` benchmarks until real multi-semester institutional outcomes are collected.
