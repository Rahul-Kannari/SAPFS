# Competing State-of-the-Art Methods Reproduction & Fair Comparison Report

## 1. Fair Comparison Protocol & Methodology Separation

Published metrics across educational data mining literature frequently appear inflated because prior works apply random row splitting across repeat student enrollments, perform SMOTE oversampling prior to cross-validation, or reveal late-semester dropout/unregistration variables. To enable a **scientifically fair, apples-to-apples benchmark**, SAPFS Phase II strictly separates:
1. **Literature-Reported Figures** (documented in `STATE_OF_THE_ART_COMPARISON.csv` for historical context only — never compared directly as paired metrics).
2. **Locally Reproduced Competing Architectures (`reproduced_sota_comparison.csv`)**: Four recent 2025–2026 architectures re-implemented cleanly in `ml_service/run_reproduced_sota.py` and executed on **identical, leakage-free, student-disjoint splits** without SMOTE oversampling or post-cutoff target leakage.

## 2. Paired Reproduction on SAPFS-Longitudinal-v3 (Seed 42 Student-Disjoint Holdout, `N_train=9,793`, `N_test=2,107`)

| Method (Adapted) | Source DOI | MAE | RMSE | R² | Tol ±0.50 | Tol ±1.00 | At-Risk F1 | ROC-AUC | Brier |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Xiao et al. (2026) Adapted** [4-Tree Ridge Stacker] | `10.1007/s44163-026-02328-3` | 0.4698 | 0.5961 | 0.6892 | 61.08% | 91.36% | 0.7052 | 0.9135 | 0.0945 |
| **Wu et al. (2026) Adapted** [HGB + Platt Calibration] | `10.1371/journal.pone.0352867` | 0.4738 | 0.6019 | 0.6832 | 60.84% | 91.03% | 0.7053 | 0.9133 | 0.0947 |
| **Kalita et al. (2025) Adapted** [BiLSTM-BiGRU-BiLSTM] | `10.3389/feduc.2025.1581247` | 0.4743 | 0.6022 | 0.6828 | 60.32% | 90.89% | 0.6999 | 0.9139 | 0.0942 |
| **SAPFS Fixed Ridge Stacking-5 (Ref)** | This Work | **0.4648** | **0.5901** | **0.6954** | 61.60% | 91.79% | 0.7097 | **0.9162** | 0.1039 |
| **HAUS-SAPFS Adaptive Gating (Proposed)** | This Work | **0.4648** | 0.5902 | **0.6954** | **61.70%** | **91.88%** | **0.7131** | 0.9152 | **0.0939** |

- **Findings on SAPFS**:
  - Adding the masked BiLSTM-Attention branch and isotonic/convex uncertainty calibration enables both **SAPFS Fixed Stacking-5** and **HAUS-SAPFS** to outperform Xiao et al. (2026) adapted (`-0.0050 MAE`), Wu et al. (2026) adapted (`-0.0090 MAE`), and Kalita et al. (2025) adapted (`-0.0095 MAE`).
  - Removing SMOTE leakage from deep sequence networks (`Kalita et al., 2025`) reveals true generalizable F1 (`0.6999` vs headline `>95%` reported on SMOTE-duplicated static rows in literature).

## 3. Paired Reproduction on Real-World OULAD Week 8 Causal Holdout (`N_train=22,863`, `N_test=4,838`)

| Method (Adapted) | Source DOI | Accuracy | Balanced Acc | At-Risk F1 | ROC-AUC | PR-AUC | Brier | ECE | Fit Time (s) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Omarbekova et al. (2026) Adapted** [Dual-Stream BiLSTM-Attn + MLP] | `10.3389/frai.2026.1811886` | 0.7974 | 0.8005 | 0.7925 | 0.8821 | 0.9103 | 0.1369 | 0.0194 | 180.66 |
| **Wu et al. (2026) Adapted** [HGB + Platt Calibration] | `10.1371/journal.pone.0352867` | **0.8051** | **0.8073** | 0.8038 | 0.8855 | 0.9126 | 0.1348 | 0.0172 | **5.94** |
| **SAPFS Fixed Logistic Stacking-5 (Ref)** | This Work | 0.8016 | 0.8028 | **0.8044** | **0.8864** | 0.9133 | 0.1365 | 0.0485 | — |
| **HAUS-SAPFS Adaptive Gating (Proposed)** | This Work | 0.8049 | 0.8070 | 0.8039 | **0.8864** | **0.9134** | **0.1343** | **0.0167** | — |

- **Findings on OULAD**:
  - **HAUS-SAPFS** improves over **Omarbekova et al. (2026)** dual-stream deep fusion (`ROC-AUC 0.8864 vs 0.8821`, `AtRisk F1 0.8039 vs 0.7925`, `PR-AUC 0.9134 vs 0.9103`, lower Brier & ECE).
  - **Wu et al. (2026) Calibrated HGB** achieves highly competitive performance in just `5.94s`, establishing an explicit compute-accuracy Pareto baseline (`ROC-AUC 0.8855` vs HAUS `0.8864`, Brier `0.1348` vs HAUS `0.1343`, ECE `0.0172` vs HAUS `0.0167`).
  - Under selective abstention (`reproduced_sota_summary.json`), retaining the top `70%` confident predictions lifts `Wu 2026` selective At-Risk F1 to `0.8935` (`ROC-AUC 0.9339`), corroborating the practical utility of uncertainty-guided human triage in educational early warning.
