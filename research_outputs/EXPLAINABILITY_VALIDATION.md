# Explainable AI Validation Report (Phase 15)

## 1. Exact Mathematical Formulation for Stacking Ensemble Explanations

In the 4-tree sub-stack $f_{\text{stack4}}(x) = \beta_0 + \sum_{m=1}^{4} w_m f_m(x)$ (Ridge weights `catboost = 0.4475`, `xgboost = 0.3354`, `lightgbm = 0.2683`, `random_forest = -0.0293`), exact Shapley value linearity guarantees that the feature-$j$ attribution of the linear meta-learner is identically:

$$\phi_{\text{ens}}(j, x) = \sum_{m=1}^{4} w_m \cdot \phi_m(j, x)$$

where $\phi_m(j, x)$ is computed via exact **TreeSHAP** (`shap.TreeExplainer`) on standardized inputs (`ml_service/agents/explainability_agent.py`). In the full 5-model hybrid ensemble (`stacking_5`), the temporal `BiLSTM-Attention` base prediction receives Ridge weight `w_lstm = 0.4322`, whose sequence-level importance complements the exact additive tree decomposition reported here (`N_sub = 400` deterministic Protocol B test rows).

## 2. Quantitative Consistency & Cross-Fold Stability

- **TreeSHAP vs Permutation Importance Agreement (`xgboost`, N_repeats = 10):** Spearman rank correlation **$\rho = 0.8927$** ($p < 10^{-6}$).
- **Cross-Fold TreeSHAP Rank Consistency (5 GroupKFold Student-Disjoint Folds):**
  - **Mean Pairwise Spearman $\rho$:** **`0.9738`**
  - **Minimum Pairwise Spearman $\rho$:** **`0.9544`**

## 3. Top 12 Features: Mean |SHAP| vs Permutation Importance

| Rank | Feature | Mean \|TreeSHAP\| (SGPA) | Permutation Importance (R²) | Causal Group |
|---:|---|---:|---:|---|
| 1 | `sgpa` | 0.44131 | 0.36520 | Cutoff Academic State |
| 2 | `academic_health` | 0.11187 | 0.02618 | Engineered Composite |
| 3 | `avg_internal_marks` | 0.06494 | 0.00810 | Cutoff Assessment |
| 4 | `sgpa_roll3_mean` | 0.05460 | 0.01167 | Engineered Rolling Trajectory |
| 5 | `cgpa` | 0.04432 | 0.00721 | Cutoff Cumulative GPA |
| 6 | `avg_quiz_score` | 0.02942 | 0.00236 | Cutoff Assessment |
| 7 | `learning_intensity` | 0.02285 | 0.00233 | Engineered Behavioral |
| 8 | `daily_learning_time_mins` | 0.02274 | 0.00230 | Behavioral Telemetry |
| 9 | `digital_engagement` | 0.02030 | 0.00061 | Engineered Engagement |
| 10 | `assignment_rate` | 0.01981 | 0.00320 | Cutoff Coursework |
| 11 | `performance_delta` | 0.01954 | 0.00674 | Engineered Momentum |
| 12 | `credit_completion_rate` | 0.01809 | 0.00190 | Cutoff Credit Progress |

*Full 31-feature table:* [shap_vs_permutation.csv](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/tables/shap_vs_permutation.csv)

## 4. Generated Explainability Figures

- **Global Ranking:** [shap_global_bar.png](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/figures/shap_global_bar.png)
- **Beeswarm Attribution Distribution:** [shap_beeswarm.png](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/figures/shap_beeswarm.png)
- **Feature Dependence (`sgpa` & `attendance_pct`):** [shap_dependence.png](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/figures/shap_dependence.png) — clearly visualizes monotonic `sgpa` attribution and the **nonlinear `< 75%` attendance threshold drop** encoded in the DGP.
- **Local At-Risk Case Study (`True Next SGPA = 5.32`, Predicted `f(x) = 4.621`):** [shap_waterfall_at_risk.png](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/figures/shap_waterfall_at_risk.png)
- **Local High-Performing Case Study (`True Next SGPA = 8.90`, Predicted `f(x) = 8.472`):** [shap_waterfall_high_perf.png](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/figures/shap_waterfall_high_perf.png)
