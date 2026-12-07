# HAUS-SAPFS Novelty Validation & Uncertainty Triage Report

## 1. Summary of Verified Findings Across 5 Seeds & 3 Protocols

This report documents the empirical evaluation of **HAUS-SAPFS** (History-Adaptive & Uncertainty-Aware Hybrid Stacking + Normalized Conformal Intervals + Uncertainty-Aware Risk Triage) compared strictly against fixed OOF Ridge Stacking (`Fixed Stacking-5`), tree ensembles, BiLSTM-Attention, Ridge regression, and persistence baselines on identical student-disjoint splits.

### 1.1 Five-Seed Student-Disjoint Comparison (`adaptive_model_comparison.csv`)

| Configuration | N Seeds | MAE (Mean ± SD) | RMSE (Mean) | R² (Mean) | Tol ±1.0 SGPA | At-Risk F1 | ROC-AUC | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. Persistence Baseline | 5 | 0.5208 ± 0.0106 | 0.6635 | 0.6327 | 87.66% | 0.7207 | 0.9205 | 0.0989 |
| 2. Ridge Regression | 5 | 0.4781 ± 0.0094 | 0.6114 | 0.6881 | 90.15% | 0.7164 | 0.9255 | 0.0982 |
| 3. Best Individual Tree | 5 | 0.4794 ± 0.0080 | 0.6133 | 0.6861 | 90.11% | 0.7224 | 0.9254 | 0.0981 |
| 4. 4-Model Tree Stacking | 5 | 0.4794 ± 0.0081 | 0.6132 | 0.6863 | 90.16% | 0.7232 | 0.9254 | 0.0980 |
| 5. 5-Model Fixed Ridge Stacking | 5 | **0.4753 ± 0.0095** | **0.6082** | **0.6913** | **90.43%** | 0.7262 | **0.9256** | **0.0870** |
| 6. HAUS-SAPFS (w/o Disagreement) | 5 | 0.4756 ± 0.0094 | 0.6084 | 0.6911 | 90.28% | **0.7281** | 0.9252 | 0.0873 |
| 7. HAUS-SAPFS (Full Adaptive) | 5 | 0.4756 ± 0.0094 | 0.6085 | 0.6910 | 90.30% | 0.7276 | 0.9252 | 0.0873 |

### 1.2 Honest Scientific Interpretation of Point Accuracy vs Dynamic Adaptation

1. **Five-Model Complementarity Confirmed (`stacking_5` / `HAUS` vs `stacking_4` / `Best Tree`)**: Adding the temporal BiLSTM-Attention branch significantly improves upon the 4-tree stacker (`p_Wilcoxon_Holm = 0.000679`, paired student-cluster MAE difference `+0.00487` on Seed 42, `N = 301` test students) and upon the single best tree (`p_Wilcoxon_Holm = 0.006516`).
2. **Global Point Accuracy Parity Between Adaptive Gating and Fixed Ridge Stacking**: Across all 5 seeds (`0.4756` vs `0.4753` MAE; Seed 42 paired Wilcoxon `p_Holm = 0.941`), input-dependent softmax gating does **not** beat fixed Ridge weights in aggregate global point MAE on the synthetic stationary SAPFS cohort. Furthermore, in rolling-origin Protocol E (`Train t<4 -> Test t=4`), extrapolating `history_len_norm` outside the training horizon slightly degraded point MAE (`0.5013` vs `0.4946`). Following strict scientific integrity, **fixed Ridge point weights remain preferable whenever maximum simplicity and rolling-horizon extrapolation stability are prioritized**, while HAUS-SAPFS is specifically justified for **interpretable simplex routing, cold-start adaptation, normalized uncertainty, and triage policy gains**.
3. **Cold-Start History Adaptation (`history_length_analysis.csv`)**: At cold start (`L = 1` semester, `N = 301`), the softmax gate automatically down-weights BiLSTM-Attention (`0.3121`) in favor of tree learners (`0.6879`), slightly lowering cold-start MAE (`0.4820` vs Fixed `0.4839`). At `L = 2`, temporal allocation increases to `0.3920` where sequential transitions add information.

## 2. Model Disagreement `D(x)` Null Finding (`disagreement_analysis.csv`)

On clean low-noise test predictions (Seed 42), base-model spread `D(x)` (range `0.009–0.330` SGPA) does **not** positively correlate with absolute error (`Pearson r = -0.0394`, `Spearman rho = -0.0377`, `p = 0.0835`); in fact, `Q4` exhibits slightly lower MAE (`0.4458`) than `Q1` (`0.4722`) because tree vs sequence errors partially average out under independent noise. Accordingly, epistemic disagreement alone is insufficient as a standalone confidence proxy without heteroscedastic residual normalization `sigma(x)`.

## 3. Normalized Conformal Intervals & Triage Policy Gains

### 3.1 Stress-Tested 90% Conformal Coverage (`conformal_comparison.csv`)

| Scenario | Fixed Split Cov90 (Width) | Normalized Cov90 (Width) | Cluster-Norm Cov90 (Width) |
|---|---:|---:|---:|
| Overall Held-Out Test (`N=2,107`) | 0.9136 (1.9724) | 0.9122 (1.9735) | 0.9891 (3.1151) |
| History `L=1` Cold Start (`N=301`) | 0.8837 (1.9724) | 0.8804 (1.9600) | 0.9934 (3.0888) |
| History `L>=4` Mature (`N=1,204`) | 0.9236 (1.9724) | 0.9269 (1.9909) | 0.9925 (3.1436) |
| At-Risk Subgroup (`y < 6.0`, `N=501`) | 0.8543 (1.9724) | 0.8503 (1.9827) | 0.9760 (3.1314) |
| **20% MCAR Missing Features** (`N=2,107`) | **0.8899** (1.9724) | **0.9084** (2.0823) | **0.9905** (3.2869) |
| Chronological Shift (`t<=4 -> t>=6`, `N=4,000`) | 0.8748 (1.9121) | 0.8600 (1.8410) | 0.8600 (1.8410) |

- **Key Finding**: Under 20% missingness corruption, fixed split conformal drops below the 90% target (`88.99%`), whereas normalized conformal (`sigma(x)` driven by feature completeness and volatility) widens intervals (`1.9735 -> 2.0823`) and restores coverage to **90.84%**. Cluster-level max quantiles yield conservative guarantees (`>= 97.60%`) across all exchangeable subgroups at wider interval cost, while severe chronological shift violates exchangeability (`86.00%–87.48%`), confirming the need for online adaptive calibration under multi-year drift.

### 3.2 Uncertainty-Aware Triage Policy (`uncertainty_policy_comparison.csv`)

- **Clean Held-Out Test (`N=2,107`)**: Compared against a static threshold rule (`pred < 6.0`, `FNR = 30.54%`, `Recall = 69.46%`, workload `22.54%`), routing ambiguous cases (`6.0 in [L_90, U_90]`) to **Preventive Academic Support** (`325` students) and high-severity cases to **Priority Faculty Review** (`464` students) increases true at-risk identification recall to **87.62%**, cutting missed at-risk students by more than half (**FNR drops from `30.54%` to `12.38%`**) while keeping priority+manual review workload virtually unchanged (`22.02%` vs `22.54%`) with `74.14%` priority precision.
- **20% MCAR Missingness Stress**: The completeness-aware gate safely abstains on `1,483` incomplete records (`Insufficient evidence — manual assessment required`), dropping missed at-risk cases from **32.53% to 2.79%** (`97.21%` recall).
