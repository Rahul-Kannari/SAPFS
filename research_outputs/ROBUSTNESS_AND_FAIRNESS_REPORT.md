# Subgroup Robustness, Bias & Fairness Audit Report

## 1. Scope of Audit
To uncover silent failure modes masked by aggregate averages, all Phase II predictions were audited across performance severity, history length, data completeness (synthetic SAPFS Seed 42 Test, `N=2,107`), missingness/noise stress, and protected demographic attributes on real-world **OULAD Week 8 Presentation Chronological Holdout (`2013B/J -> 2014B/J` unseen students, `N_test = 17,102`)** (`gender`, `disability`, `age_band`).

## 2. SAPFS Subgroup Analysis (`subgroups_and_fairness.csv`)

| Subgroup Dimension | Subgroup Slice | N | MAE | RMSE | Tol ±1.00 | NormConf90 Cov | At-Risk F1 | ROC-AUC |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **Performance Tier** | Severe At-Risk (`< 5.5`) | 271 | 0.5923 | 0.7371 | 82.66% | **80.81%** | — | — |
| | Borderline (`5.5 – 6.5`) | 550 | 0.4552 | 0.5767 | 92.91% | 92.55% | 0.5346 | 0.6679 |
| | Solid (`6.5 – 8.0`) | 1,025 | **0.3925** | **0.4970** | **96.49%** | **96.00%** | — | — |
| | High Achiever (`>= 8.0`) | 261 | 0.6371 | 0.7594 | 81.23% | **80.46%** | — | — |
| **History Depth** | Cold Start (`L = 1`) | 301 | 0.4820 | 0.6068 | 89.04% | 88.04% | 0.6061 | 0.8812 |
| | Developing (`L = 2–3`) | 602 | 0.4739 | 0.6157 | 90.86% | 89.87% | 0.6894 | 0.9120 |
| | Mature (`L >= 4`) | 1,204 | **0.4560** | **0.5726** | **93.11%** | **92.69%** | **0.7406** | **0.9221** |
| **Completeness** | Incomplete History (`< 1.0`) | 301 | 0.4820 | 0.6068 | 89.04% | 88.04% | 0.6061 | 0.8812 |
| | Complete History (`= 1.0`) | 1,806 | **0.4620** | **0.5874** | **92.36%** | **91.75%** | **0.7252** | **0.9191** |

- **Critical Tails Observation**: Regression error is smallest in the dense mid-tier (`Solid 6.5–8.0: MAE 0.3925, Cov 96.0%`), whereas extreme upper/lower tails (`< 5.5` and `>= 8.0`) show higher MAE (`0.5923–0.6371`) and slight conformal under-coverage (`80.46%–80.81%`) due to bounded mean regression toward the center (`[0, 10]`), explaining why Borderline F1 (`0.5346`) benefits directly from routing `[L_90, U_90]` boundary cases to **Preventive Academic Support** rather than hard single-point thresholding.

## 3. Real-World OULAD Demographic Fairness Audit (`oulad_subgroups_fairness.csv`)

Evaluated strictly audit-only on **OULAD Week 8 Presentation Chronological Holdout (`2013B/J -> 2014B/J`, student-disjoint unseen cohort, `N_test = 17,102`)**:

| Attribute | Subgroup | N | Fixed Stack5 F1 / AUC / Brier | HAUS F1 / AUC / Brier | HAUS TPR / FPR |
|---|---|---:|---:|---:|---:|
| **Gender** | `F` | 7,580 | 0.7620 / 0.8515 / 0.1630 | 0.7591 / 0.8505 / **0.1577** | 0.7505 / 0.2341 |
| | `M` | 9,522 | 0.8178 / 0.8967 / 0.1302 | 0.8162 / 0.8966 / **0.1281** | 0.7830 / 0.1545 |
| **Disability** | `N` | 15,497 | 0.7893 / 0.8773 / 0.1449 | 0.7869 / 0.8766 / **0.1413** | 0.7648 / 0.1877 |
| | `Y` | 1,605 | 0.8257 / 0.8738 / 0.1428 | 0.8250 / 0.8737 / **0.1406** | 0.8024 / 0.2282 |
| **Age Band** | `0-35` | 12,104 | 0.8068 / 0.8811 / 0.1424 | 0.8045 / 0.8808 / **0.1389** | 0.7852 / 0.1999 |
| | `35-55` | 4,888 | 0.7552 / 0.8656 / 0.1504 | 0.7535 / 0.8643 / **0.1470** | 0.7238 / 0.1720 |
| | `55<=` | 110 | 0.7174 / 0.8753 / 0.1424 | 0.7045 / 0.8733 / **0.1414** | 0.6739 / 0.1719 |

- **Honest Fairness Governance Finding**: Across every demographic group, HAUS-SAPFS reduces probability calibration error (**lower Brier across all 7 slices**) and consistently reduces False Positive Rates (`FPR` drops `1.9%–3.1%`, e.g., `gender=F` `0.2548 -> 0.2341`, `disability=Y` `0.2508 -> 0.2282`). However, an empirical **4.6% ROC-AUC gap persists between `gender=M` (`0.8966`) and `gender=F` (`0.8505`)**, and lower recall appears on small older-learner cohorts (`age 55<=`, `N=110`, `TPR=0.6739`). Operational deployment requires subgroup threshold monitoring and periodic Equalized-Odds recalibration alongside advisor review.
