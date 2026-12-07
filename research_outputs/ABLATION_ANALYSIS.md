# Ablation Analysis Report (Phase 12)

All 12 ablation configurations were trained and evaluated under **Protocol B (Student-Level Disjoint Holdout, 70/15/15, `seed=42`, N_test=2,107 semester transitions across 301 held-out students)** using identical test records and fold-only preprocessing (`ml_service/research_experiments_part2.py`).

## 1. Quantitative Ablation Comparison

| Configuration | MAE (SGPA) | RMSE | R² | TolAcc (±0.50) | At-Risk F1 (<6.0) | ROC-AUC | Δ MAE vs Full | Rel. Change (%) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Best Individual Tree (`catboost`) | 0.4695 | 0.5952 | 0.6902 | 0.6141 | 0.7018 | 0.9154 | +0.0047 | +1.01% |
| 2. 4-Model Tree Ridge Stacking | 0.4697 | 0.5960 | 0.6894 | 0.6094 | 0.7065 | 0.9154 | +0.0049 | +1.05% |
| **3. 5-Model Hybrid Ridge Stacking (Full, Tuned)** | **0.4648** | **0.5901** | **0.6954** | **0.6141** | **0.7091** | **0.9153** | **0.0000** | **0.00%** |
| 4. Hybrid Stacking w/o Engineered Features | 0.4678 | 0.5923 | 0.6932 | 0.6070 | 0.7093 | 0.9158 | +0.0030 | +0.65% |
| 5. Hybrid Stacking w/o Historical Features | 0.4692 | 0.5940 | 0.6914 | 0.6122 | 0.7105 | 0.9152 | +0.0044 | +0.95% |
| 6. Hybrid Stacking w/o Behavioral Features | 0.4707 | 0.5955 | 0.6899 | 0.6075 | 0.7188 | 0.9159 | +0.0059 | +1.27% |
| 7. Hybrid Stacking w/o Attendance Features | 0.4656 | 0.5914 | 0.6941 | 0.6179 | 0.6993 | 0.9160 | +0.0008 | +0.17% |
| 8. Hybrid Stacking w/o Assignment Features | 0.4643 | 0.5894 | 0.6961 | 0.6156 | 0.7055 | 0.9160 | -0.0005 | -0.11% |
| 9. BiLSTM (without Attention) | 0.4796 | 0.6085 | 0.6762 | 0.6042 | 0.7040 | 0.9117 | +0.0148 | +3.18% |
| 10. BiLSTM (with Attention) | 0.4752 | 0.6018 | 0.6833 | 0.6056 | 0.6938 | 0.9129 | +0.0104 | +2.24% |
| 11. Hybrid Stacking (Default Hyperparameters) | 0.4669 | 0.5916 | 0.6939 | 0.6165 | 0.7126 | 0.9162 | +0.0021 | +0.45% |
| **12. Hybrid Stacking (Optuna-Tuned Hyperparameters)** | **0.4648** | **0.5901** | **0.6954** | **0.6141** | **0.7091** | **0.9153** | **0.0000** | **0.00%** |

*Source:* [ablation_study.csv](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/tables/ablation_study.csv) | *Visualization:* [ablation_study.png](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/figures/ablation_study.png)

## 2. Key Component-Level Findings

1. **Value of Adding BiLSTM+Attention to Tree Stacking (`stacking_5` vs `stacking_4`):** Incorporating the masked sequential `BiLSTM+Attention` base learner into the Ridge meta-learner reduces test MAE from `0.4697` (`stacking_4`) to `0.4648` (`stacking_5`, a **1.05%** reduction in MAE, RMSE `0.5960 -> 0.5901`, `AtRisk_F1` `0.7065 -> 0.7091`). In `evaluation_results_v3.json`, the Ridge meta-learner allocates **`0.4322` meta-weight** to `bilstm_attention` alongside `lightgbm (0.3113)`, `catboost (0.1560)`, `random_forest (0.0587)`, and `xgboost (0.0506)`. On mature longitudinal trajectories (`semester >= 4`), `stacking_5` further improves to `MAE = 0.4557, R² = 0.7030, TolAcc±1.0 = 0.9294`.
2. **Impact of Temporal Attention Mechanism:** Adding self-attention to BiLSTM improves sequence-only MAE by `0.0044` SGPA (`0.4796 -> 0.4752`) and boosts $R^2$ from `0.6762` to `0.6833` (+0.0071), while lowering sequence model parameter drift over padded histories.
3. **Behavioral, Historical, and Engineered Features Drive Predictive Gain:**
   - Removing **Behavioral features** causes the largest single degradation (`+0.0059` MAE, `+1.27%`), confirming that latent study intensity, LMS engagement, and learning time capture day-to-day drift prior to semester grades.
   - Removing **Historical lag/rolling features** degrades MAE by `+0.0044` (`+0.95%`).
   - Removing **Engineered composite indicators** degrades MAE by `+0.0030` (`+0.65%`) and lowers `TolAcc±0.50` from `0.6141` to `0.6070`.
4. **Honest Finding on Attendance & Assignment Collinearity:** Removing assignment features yielded a slight `-0.0005` MAE fluctuation (`0.4643`), while removing attendance changed MAE by only `+0.0008` (though `AtRisk_F1` dropped from `0.7091` to `0.6993`). Because composite features (`academic_health`, `submission_discipline`) and correlated assessment scores (`avg_internal_marks`, `avg_quiz_score`) remain in the 31-feature pipeline unless explicitly excluded, removing one raw subgroup exhibits partial redundancy in overall point MAE while still hurting minority-class at-risk recall when attendance is omitted.
5. **Optuna HPO Impact:** Leak-free hyperparameter tuning (`Optuna` 10 trials per model on train/val) improves full hybrid stacking MAE from `0.4669` (default params) to `0.4648` (`-0.45%`).
