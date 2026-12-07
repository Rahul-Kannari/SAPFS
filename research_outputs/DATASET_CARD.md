# Dataset Card — SAPFS Academic Forecasting Benchmarks

## 1. Benchmark Identification
- **Primary Longitudinal Benchmark:** `SAPFS-Longitudinal-v3` (Generated via `ml_service/data_generator.py`)
- **Public Reference (Demo/UI Only):** Kaggle Student Learning Performance (`freshersstaff/student-learning-performance-dataset`, CC0)
- **External Real-World Validation:** UCI Student Performance (`student-mat.csv`, `student-por.csv`, Cortez & Silva 2008, CC BY 4.0)

## 2. Dataset Composition (`SAPFS-Longitudinal-v3`, Seed 42)
- **Students:** 2,000 synthetic undergraduate trajectories
- **Semesters Observed:** 8 semesters per student (16,000 total rows; **14,000** causal $t \to t+1$ forecasting records after dropping terminal semester $t=8$)
- **Canonical Feature Count:** 31 causal features (22 cutoff observables + 9 causal engineered indicators)
- **Natural Missingness:** 4,000 raw `NaN` entries (`2,000` in `prev_sgpa` and `2,000` in `prev_cgpa` at semester $t=1$, imputed strictly inside training folds)
- **Scale & Target:** Continuous `next_sgpa` $\in [0.0, 10.0]$ (Mean `6.80`, SD `1.10`); Binary At-Risk label $\text{SGPA}_{t+1} < 6.0$ (Prevalence `23.16%`)

## 3. Intended Uses & Limitations
- **Intended Use:** Benchmarking leakage-free tabular, sequential, and hybrid ensemble forecasting algorithms; evaluating split conformal uncertainty intervals, risk calibration, and SHAP attributions under controlled longitudinal dynamics.
- **Explicit Limitation:** `SAPFS-Longitudinal-v3` and `student_performance_dataset.csv` are synthetic datasets and **must not** be presented as empirical institutional university transcripts. Generalization to real student records is separately evaluated on the UCI Student Performance datasets (`student-mat.csv`, `student-por.csv`).

## 4. Associated Artifacts
- `research_outputs/DATA_DICTIONARY.csv`
- `research_outputs/DATASET_STATISTICS.csv`
- `research_outputs/DATASET_PROVENANCE.md`
