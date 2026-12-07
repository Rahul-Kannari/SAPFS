# SAPFS — Final Research Validation Report

**Project:** Smart Academic Performance Forecasting Using Time-Series Data: An Explainable Ensemble and Agentic AI Framework (SAPFS)  
**Validation Suite:** `ml_service/run_research_suite.py` (`--mode research`)  
**Master Outputs:** [experiment_results.json](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/experiment_results.json) | [evaluation_results_v3.json](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/ml_service/models/evaluation_results_v3.json)

---

## 1. Executive Summary of Corrections

Prior to this overhaul, the repository exhibited **19 methodological and engineering defects** ([PROJECT_AUDIT.md](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/PROJECT_AUDIT.md)), including pre-split imputation/scaling leakage (`AUD-01`), student-level train/test contamination (`AUD-02`), target/state duplication (`prev_cgpa == cgpa`, `AUD-03`), a $\sigma=0.12$ over-deterministic generator producing misleading $R^2 \approx 0.979$ (`AUD-04`), unintegrated BiLSTM claims (`AUD-05`), off-by-one sequence alignment (`AUD-06`), fabricated hardcoded `PAPER_METRICS` (`AUD-07`), and misrepresentation of a near-zero-signal Kaggle CSV (`max |r| = 0.0108`, `AUD-10`).

Every defect has been repaired without removing any Admin, Faculty, or Student functionality. On the **leak-free, non-stationary longitudinal benchmark (`SAPFS-Longitudinal-v3`, 2,000 students × 8 semesters = 14,000 causal transitions, AR(1) effort, stochastic shocks)** across **5 random seeds (`42, 123, 2026, 2027, 3407`)**, the genuine **5-Model Hybrid Ridge Stacking Ensemble** (`XGBoost + LightGBM + CatBoost + Random Forest + masked BiLSTM-Attention`) achieves:

- **5-Seed Multi-Run Performance:** `MAE = 0.4763 ± 0.0088` (95% CI `±0.0110`), `RMSE = 0.6091 ± 0.0145`, `R² = 0.6904 ± 0.0198`, `TolAcc(±0.50) = 60.86%`, `TolAcc(±1.00) = 90.31%`, `At-Risk F1 = 0.7292`, `ROC-AUC = 0.9250`, and **lowest Brier Score (`0.0873`)** across all 14 evaluated models.
- **Mature Trajectory Sub-Cohort (`semester >= 4`, Seed 42):** `MAE = 0.4557`, `RMSE = 0.5721`, `R² = 0.7030`, `TolAcc(±1.00) = 92.94%`, widening its margin over both `stacking_4` (`0.4619`) and `xgboost` (`0.4616`).
- **Uncertainty & Probability Calibration (Seed 42):** Split Conformal empirical coverage = **`91.12%`** (nominal `90%`, avg width `1.953` SGPA) and **`95.16%`** (nominal `95%`, avg width `2.356` SGPA); Platt Sigmoid calibration lowers risk ECE by **60.2%** (`0.0999 -> 0.0398`, Brier `0.1039 -> 0.0934`).
- **Real-World Generalization (UCI Student Performance, 5-Fold CV):** On Mathematics (`student-mat.csv`, Sequential with `G1, G2`), **Tree Ridge Stacking achieves the best regression accuracy (`MAE = 0.9920, RMSE = 1.5324, R² = 0.8878`, At-Risk `ROC-AUC = 0.9732`)**, outperforming Ridge, RF, XGBoost, LightGBM, and CatBoost.

---

## 2. Direct Evidence for Research Questions (RQ1–RQ6)

### RQ1: How severely does data leakage inflate reported academic forecasting accuracy?
- **Pre-fix legacy claims vs corrected pipeline:** Hardcoded/over-deterministic legacy results claimed `99.9%` accuracy and `R² = 0.979` (`CAE = 0.1205, R² = 0.9780` on the $\sigma=0.12$ DGP even under clean splits, due to near-noiseless linear leakage of latent ability into internal marks).
- **Optimistic row-split bias (`Protocol A` vs `Protocol B`/`C`):** When students share latent traits across semesters, row-level splitting (`Protocol A`) evaluates on seen students; chronological forward transfer (`Protocol C: train t<=4 -> test t>=6`) increases `stacking_5` MAE from `0.4647` (Protocol B) to `0.4907` (+0.026 SGPA) due to authentic temporal drift, while 5-fold GroupKFold (`Protocol D`) yields `MAE = 0.4765, R² = 0.6957, At-Risk F1 = 0.7309, ROC-AUC = 0.9280`.

### RQ2: Does combining tree models and masked BiLSTM-Attention via OOF Ridge stacking outperform tree-only stacking and individual base learners?
- **Yes (statistically verified against all trees, BiLSTM-Attn, and 4-tree stack):** Under student-clustered hypothesis testing (`N = 301` students, Holm-Bonferroni corrected, [STATISTICAL_SIGNIFICANCE.md](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/STATISTICAL_SIGNIFICANCE.md)), `stacking_5` significantly outperforms `stacking_4` (`ΔMAE = +0.00492, d = 0.1617, p_Wilcoxon_Holm = 0.00558`), `catboost` (`p = 0.00980`), `xgboost` (`p = 0.02459`), `lightgbm` (`p = 0.00119`), `bilstm_attention` (`p = 0.00558`), and `persistence_baseline` (`p < 0.0001`). The Ridge meta-learner assigns substantial complementary weight to `bilstm_attention` (`w = 0.4322`) alongside `lightgbm` (`0.3113`), `catboost` (`0.1560`), `random_forest` (`0.0587`), and `xgboost` (`0.0506`).
- **Nuance & Scientific Honesty:** Regularized `ridge_regression` ties `stacking_5` closely on overall `seed=42` MAE (`0.4653` vs `0.4648`, `p_Wilcoxon_Holm = 0.2366`, non-significant) because AR(1) grade carry-over is strongly linear, whereas `stacking_5` wins over 5 seeds on RMSE (`0.6091 vs 0.6114`), At-Risk F1 (`0.7292 vs 0.7164`), and calibrated Brier score (`0.0873 vs 0.0982`).

### RQ3: Does recursive stacked forecasting outperform direct multi-horizon neural forecasting across $h \in \{1, 2, 3\}$?
- Evaluated from cutoff semester $t=4$ ([multi_horizon_forecasting.csv](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/tables/multi_horizon_forecasting.csv)):
  - **`h=1` (Sem 5):** Recursive `stacking_5` `MAE = 0.4969, R² = 0.6734` vs Direct BiLSTM-Attn `MAE = 0.6109, R² = 0.5302`
  - **`h=2` (Sem 6):** Recursive `stacking_5` `MAE = 0.5671, R² = 0.5808` vs Direct BiLSTM-Attn `MAE = 0.6037, R² = 0.5061`
  - **`h=3` (Sem 7):** Recursive `stacking_5` `MAE = 0.6292, R² = 0.4856` vs Direct BiLSTM-Attn `MAE = 0.6502, R² = 0.4504`
- Closed-loop updating of cumulative `prev_cgpa`/`prev_sgpa` via the hybrid ensemble clearly outperforms direct 3-output neural heads at all 3 horizons, with predictable monotonic uncertainty growth across horizon distance.

### RQ4: Are uncertainty intervals, risk probabilities, and SHAP attributions faithful and stable?
- **Conformal Intervals:** Empirical coverage of `91.12%` (target `90%`) and `95.16%` (target `95%`) on held-out students ([evaluation_results_v3.json](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/ml_service/models/evaluation_results_v3.json)).
- **Risk Calibration:** Platt Sigmoid reduces ECE from `0.0999` (uncalibrated) to `0.0398` ([calibration_and_confusion_matrix.png](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/figures/calibration_and_confusion_matrix.png)).
- **Explainability Stability:** Exact Ridge-weighted TreeSHAP exhibits high rank concordance with permutation importance (`Spearman ρ = 0.8927, p < 1e-6`) and strong cross-fold ranking stability across 5 GroupKFold splits (`mean ρ = 0.9738, min ρ = 0.9544`, [EXPLAINABILITY_VALIDATION.md](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/EXPLAINABILITY_VALIDATION.md)).

### RQ5: How does SAPFS generalize to an independent real-world dataset?
- On Cortez & Silva's UCI datasets ([EXTERNAL_VALIDATION.md](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/EXTERNAL_VALIDATION.md)): Sequential Math `R² = 0.8878` (`MAE = 0.9920/20`, `ROC-AUC = 0.9732`), Sequential Portuguese `R² = 0.8369` (`MAE = 0.8113/20`, `ROC-AUC = 0.9617`); Early-Warning without `G1, G2` drops to `R² = 0.2865–0.2992`, empirically quantifying the signal ceiling of behavioral/demographic predictors without historical grades.

### RQ6: What is the computational overhead of the 8-agent modular architecture?
- Benchmarked over `N = 25` held-out student trajectories ([agent_latency_benchmark.csv](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/tables/agent_latency_benchmark.csv)):
  - **Standalone 5-Model Inference:** `389.42 ms` mean (`P95 = 377.17 ms`, including initial TensorFlow warmup; steady state ~`260 ms`)
  - **Full 8-Agent Orchestrator Pipeline:** `448.33 ms` mean (`P95 = 420.15 ms`): FeatureEngineering (`40.92 ms`), Optimization (`0.68 ms`), Ensemble (`310.52 ms`), Forecasting (`0.12 ms`), RiskWarning (`17.64 ms`), Explainability TreeSHAP (`68.20 ms`), Recommendation (`0.04 ms`). Modular orchestration, conformal/calibration risk screening, TreeSHAP explanations, and multi-stakeholder advice add **only ~58.9 ms** (+15.1%) over raw inference.

---

## 3. State-of-the-Art Positioning & Key References

1. **Educational Data Mining Benchmark:** P. Cortez & A. Silva (2008), *Using Data Mining to Predict Secondary School Student Performance*, FUBUTEC — establishes the `G1, G2 -> G3` sequential benchmark (`0–20` scale) mirrored in Section 2 & External Validation.
2. **Gradient Boosted Decision Trees:** T. Chen & C. Guestrin (2016) *XGBoost* (KDD); G. Ke et al. (2017) *LightGBM* (NeurIPS); L. Prokhorenkova et al. (2018) *CatBoost* (NeurIPS) — unified here via Optuna (T. Akiba et al., KDD 2019) and GroupKFold OOF Ridge stacking rather than relying on any single tree family.
3. **Sequential Attention Modeling & Explainability:** A. Vaswani et al. (2017) / D. Bahdanau et al. (2015) attention mechanisms adapted for masked variable-length multivariate semester histories; S. M. Lundberg et al. (2020) *Nature Machine Intelligence* exact TreeSHAP leveraged through linear Shapley additivity across the meta-learner.
4. **Distribution-Free Uncertainty:** V. Vovk et al. (2005) / A. N. Angelopoulos & S. Bates (2023) Split Conformal Prediction — replaces ungrounded confidence heuristics (`0.942`) with finite-sample empirical coverage guarantees (`91.1%` / `95.2%`).

---

## 4. Known Limitations & Future Work

1. **Multi-Institutional Real-World Longitudinal Dataset Needed:** UCI captures only two prior term grades (`G1, G2`); collecting anonymized multi-semester (4–8 semester) institutional LMS + transcript cohorts (IRB-approved) is needed to validate deep `BiLSTM-Attention` temporal weights on non-synthetic trajectories.
2. **Linear Dominance Under Smooth AR(1) Dynamics:** Because cumulative GPA transitions have high linear predictability, simple Ridge regression remains highly competitive on overall point MAE (`p = 0.2366` vs `stacking_5` on `seed=42`); hybrid stacking justifies its added compute primarily through calibrated probabilities (`Brier 0.0873`), mature-trajectory error (`0.4557`), and nonlinear shock resilience.
3. **SHAP Attribution Scope in 5-Model Hybrid:** Exact linear decomposition via `TreeExplainer` covers the 4 tree learners cleanly; attributing the temporal `BiLSTM-Attention` sub-component (`w = 0.4322`) per-timestep via integrated gradients or TimeSHAP remains an extension path.
