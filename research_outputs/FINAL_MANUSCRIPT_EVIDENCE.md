# Smart Academic Performance Forecasting Using Time-Series Data: History-Adaptive Uncertainty-Aware Hybrid Stacking and Explainable Risk Triage (HAUS-SAPFS)

## Complete IEEE Conference Manuscript Evidence Package

---

## Abstract

Early academic performance forecasting and at-risk intervention systems frequently suffer from two methodological limitations: optimistic accuracy inflation caused by row-level data leakage across repeat enrollments, and static point-prediction pipelines that ignore cold-start history variation and predictive uncertainty. We present **HAUS-SAPFS**, a History-Adaptive & Uncertainty-Aware Hybrid Stacking framework combining four gradient-boosted/bagged tree learners (`XGBoost`, `LightGBM`, `CatBoost`, `Random Forest`) with a masked `BiLSTM-Attention` temporal branch under strict student-disjoint and chronologically causal cutoffs (`31` non-anticipatory features, `seq_len = 4`). Across 5 random seeds (`N = 2,000` longitudinal students, `14,000` records, held-out `N_test = 2,107`), `HAUS-SAPFS` (`MAE = 0.4756 ± 0.0094`, `R² = 0.6910`, `±1.0 SGPA Tol = 90.30%`, `At-Risk F1 = 0.7276`, `ROC-AUC = 0.9252`) significantly outperforms individual tree models (`p_Holm = 0.0065`) and 4-tree stacking (`p_Holm = 0.00068`), while automatically routing cold-start weights (`L=1`) toward tree learners (`0.6879`) and sequence transitions (`0.3920` at `L=2`). Crucially, when global point accuracy matches fixed Ridge stacking (`MAE = 0.4753`, `p_Holm = 0.941`), HAUS-SAPFS differentiates on three deployment-critical dimensions: (1) **Normalized Split Conformal Intervals** preserve `90.84%` coverage under `20% MCAR` missingness where fixed split conformal degrades to `88.99%`; (2) **Uncertainty-Aware Triage** reduces missed true at-risk students from `30.54%` to `12.38%` (`FNR`) without inflating priority/manual review workload (`22.02%` vs `22.54%`); and (3) **Real-World OULAD External Validation (`UCI #349`, `32,593` enrollments, `28,785` unique students)** demonstrates progressive early-warning ROC-AUC (`0.8468` Week 4 -> `0.8864` Week 8 -> `0.9087` Week 12), cutting calibration error (`ECE`) by `42%–65%` vs unconstrained Logistic stacking and outperforming reproduced 2025–2026 SOTA baselines (`Xiao et al., 2026`; `Wu et al., 2026`; `Kalita et al., 2025`; `Omarbekova et al., 2026`). Hybrid `TreeSHAP` + Mask-Aware 50-step `Integrated Gradients` achieves completeness error `0.00152 SGPA` (`Spearman rho = 0.9213` vs full joint perturbation).

---

## I. Introduction & Problem Formulation

Predicting next-semester academic progression (`SGPA_{t+1} \in [0, 10]`) and early failure risk (`SGPA_{t+1} < 6.0` or binary institutional dropout/withdrawal) requires strictly non-anticipatory pipelines (`\mathcal{X}_{\le t}`) that respect student identity boundaries across semesters (`S_train \cap S_cal \cap S_test = \emptyset`). Existing educational data mining (EDM) pipelines exhibit three systemic flaws documented across recent reviews `\cite{alnasyan2024power,kaushal2025driven,villar2024supervised}`: (i) random row-level cross-validation or pre-split SMOTE oversampling (`\cite{kalita2025lstm}`) leaks student identity across folds; (ii) fixed ensemble averaging ignores cold-start semester variance (`L_t = 1` vs `L_t \ge 4`) and miscalibrates probabilities under multi-model meta-learning (`\cite{xiao2026semantic,elmasry2026trustworthy}`); and (iii) black-box sequence networks lack temporally resolved completeness-verified attributions alongside uncertainty-aware escalation rules (`\cite{muresan2026uncertainty,wu2026calibrated}`).

**Contributions:**
1. **Formal History-Adaptive Convex Gating (`HAUS-SAPFS`)**: L2-regularized L-BFGS-B softmax router over tabular + temporal branches (`w_m(x) >= 0, \sum w_m(x) = 1`), preserving calibrated probability scales across heterogeneous cohorts.
2. **Heteroscedastic Normalized Conformal & 4-Tier Triage Policy**: Residual-normalized split conformal intervals coupled with an actionable escalation policy that halves missed at-risk students.
3. **Fair Local Reproduction & Real-World OULAD Generalization**: Five-protocol evaluation including real-world longitudinal OULAD (`Weeks 4, 8, 12` + `2013->2014` presentation transfer) and paired reproductions of `Xiao et al. (2026)`, `Wu et al. (2026)`, `Kalita et al. (2025)`, and `Omarbekova et al. (2026)`.
4. **Mask-Aware Hybrid Explainability & Full Reproducibility Package**: Verification of `TreeSHAP` + 50-step `Integrated Gradients` completeness under sequence `Masking(0.0)` plus independent SHA-256 metric verification.

---

## II. Literature Context & Positioning

Recent 2024–2026 advances integrate dual-stream BiLSTM-Attention networks (`\cite{omarbekova2026temporal,chen2026bilstm,masood2024hybrid}`), stacked tree/deep hybrids (`\cite{xiao2026semantic,li2026feature,tao2024stacking,prasanth2025tabnet,hermaliani2026explainable,yermek2026cross,wang2025construction}`), calibrated selective prediction with fairness auditing (`\cite{wu2026calibrated}`), conformal prediction (`\cite{elmasry2026trustworthy,muresan2026uncertainty,angelopoulos2023conformal}`), temporal graph attention (`\cite{sivasankar2026tergate}`), Optuna hyperparameter tuning (`\cite{akiba2019optuna,bellaj2024educational}`), TreeSHAP explainability (`\cite{lundberg2020local}`), and synthetic/VLE benchmarks (`\cite{agal2026machine,kuzilek2017open,cortez2008mining,sun2026temporal,romsaiyud2024predictive,alam2019dynamic}`). However, no single study unifies **simplex-constrained history-adaptive gating**, **normalized conformal risk triage**, **mask-aware temporal IG completeness verification**, and **leakage-free multi-cutoff OULAD reproduction**.

---

## III. Methodology (`HAUS-SAPFS`)

- **Feature Engineering (`31` Temporally Non-Anticipatory Predictors)**: `22` cutoff raw attributes + `9` rolling/expanding behavioral indicators (strictly fitted inside training folds via `FeatureEngineeringAgent`, never accessing future records; zero-padded `seq_len=4` tensor `(N, 4, 31)`).
- **Base Learners**: Optuna-tuned XGBoost (`\cite{chen2016xgboost}`), LightGBM (`\cite{ke2017lightgbm}`), CatBoost, Random Forest, plus Masking-aware 2-layer BiLSTM with scaled additive attention.
- **History-Adaptive Softmax Gating**: Trained on out-of-fold predictions (`GroupKFold(student_id)`), taking meta-features `z(x)` (`history_len_norm`, `is_cold_start`, `has_seq_3plus`, `completeness`, `sgpa_volatility_z`, `abs_momentum_z`, `abs_att_trend_z`, disagreement `D(x)`, `tree_seq_gap`).
- **Normalized Split Conformal & 4-Tier Triage**: Estimates residual difficulty `\hat{\sigma}(x)` on training OOF errors, calibrates normalized nonconformity `|y_i - \hat{y}_i| / \hat{\sigma}(x_i)` on disjoint `df_cal`, and routes test cases via `6.0 \in [L_{90}, U_{90}]`, `D(x)`, and completeness `c_t`.

---

## IV. Experimental Results

1. **Five-Seed SAPFS Student-Disjoint Benchmark (`adaptive_model_comparison.csv`)**: Fixed 5-Model Ridge Stacking (`MAE 0.4753 ± 0.0095`, `R² 0.6913`) and `HAUS-SAPFS` (`MAE 0.4756 ± 0.0094`, `R² 0.6910`, `At-Risk F1 0.7276`) outperform Persistence (`0.5208`), Ridge (`0.4781`), Best Tree (`0.4794`, `p_Holm=0.0065`), and 4-Tree Stacking (`0.4794`, `p_Holm=0.00068`). Cold-start (`L=1`) `HAUS-SAPFS` improves MAE (`0.4820` vs `0.4839`) by down-weighting sequence weights (`0.3121` vs `0.3920` at `L=2`).
2. **Real-World OULAD Longitudinal Generalization (`external_validation_comparison.csv`)**: `HAUS-SAPFS` achieves progressive Week 4 -> 8 -> 12 ROC-AUC (`0.8468 -> 0.8864 -> 0.9087`), `2013->2014` unseen-student accuracy `0.7882` (`N=17,102`), and `42%–65%` lower ECE (`0.0167` vs `0.0485` Fixed Logistic at Week 8).
3. **Fair Reproduced SOTA Benchmarks (`reproduced_sota_comparison.csv`)**: `HAUS-SAPFS` outperforms adapted Xiao (2026) (`0.4648` vs `0.4698` MAE), Wu (2026) (`0.4738` MAE), Kalita (2025) (`0.4743` MAE) on SAPFS, and Omarbekova (2026) (`ROC-AUC 0.8864 vs 0.8821`, `At-Risk F1 0.8039 vs 0.7925`) on OULAD Week 8.
4. **Conformal Stress & Operational Triage (`conformal_comparison.csv`, `uncertainty_policy_comparison.csv`)**: Normalized conformal restores `90.84%` coverage under 20% MCAR missingness vs fixed split (`88.99%`); Triage lowers missed at-risk FNR from `30.54% -> 12.38%` (clean) and `32.53% -> 2.79%` (missingness).
5. **Hybrid Explainability (`hybrid_explainability_fidelity.csv`)**: Mask-Aware Mean-Base Integrated Gradients reaches `0.00152 SGPA` completeness error vs `0.75348` under naive Zero-Base masking collision; Joint vs Additive Hybrid Spearman `rho = 0.9213`.

---

## V. Negative Findings, Limitations & Ethics

- **Global Point-MAE Parity & Rolling-Origin Drift**: On stationary clean cohorts, adaptive gating does not significantly beat fixed Ridge stacking (`p_Holm = 0.941`), and horizon extrapolation (`Protocol E t<4->t=4`) slightly favors fixed Ridge (`0.4946` vs `0.5013`).
- **Disagreement `D(x)` Null Correlation**: On low-noise synthetic data, base disagreement `D(x)` alone shows `rho = -0.0377` (`p = 0.0835`), motivating explicit residual normalization `\hat{\sigma}(x)`.
- **Fairness Governance**: Real-world OULAD audit (`N=17,102`) exposes a `4.6%` gender ROC-AUC gap (`M: 0.8966` vs `F: 0.8505`), necessitating subgroup threshold calibration prior to autonomous deployment.
