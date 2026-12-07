# Practical Significance, Complexity & Operational Cost-Benefit Analysis

## 1. Practical Meaning of SGPA Gains vs Operational Thresholds
- On the 0–10 SGPA grading scale, a reduction from `Persistence Baseline` (`MAE 0.5208`) to `Stacking-5` / `HAUS-SAPFS` (`0.4753–0.4756 MAE`) recovers `~0.045 SGPA` per prediction and pushes tolerance accuracy within `±1.0 SGPA` from `87.66%` to **`90.30%–90.43%`**.
- **Crucial Academic Honesty Note**: Between `Fixed Ridge Stacking-5` (`0.4753 MAE`) and `HAUS-SAPFS` (`0.4756 MAE`), point prediction difference (`0.0003` SGPA) is practically indistinguishable; practical deployment gains instead stem from **risk calibration, missingness conformal adaptation, and human triage**:
  - **Missed At-Risk Reduction**: Uncertainty-Aware Triage lowers false negatives (`FNR`) from **`30.54%` down to `12.38%`** on clean records (catching ~`91` additional at-risk students per `501` true at-risk cohort cases without inflating priority+manual review queue size: `22.02%` vs baseline `22.54%`).
  - **Safe Degradation Under Missing Data**: Under `20% MCAR` corruption, fixed conformal drops to `88.99%` coverage while Normalized Conformal preserves **`90.84%`**, and the completeness triage rule escalates ambiguous sparse records rather than issuing overconfident passing grades (`FNR 2.79%`).

## 2. Computational Cost & Model Footprint Tradeoff

| Model Tier | Training Latency | Inference Latency (`N=2,107` / Single Student) | Interpretability Cost | When Recommended |
|---|---|---|---|---|
| **Ridge / HGB Solo** (`Wu 2026`) | `~5.8s` | `~0.02s` (`< 1 ms` per student) | Fast coefficient / TreeSHAP (`~25 ms`) | Edge/low-CPU environments or ultra-fast screening benchmarks |
| **Fixed Stacking-5** (`Trees + BiLSTM`) | `~288.5s` (CPU OOF 5-seed avg) | `1,839.8 ms` batch (`< 1 ms/student`) | TreeSHAP + IG MeanBase (`96.4 ms`) | Static low-missingness institutional batch forecasting |
| **HAUS-SAPFS + Triage Policy** | `+ < 0.8s` L-BFGS-B meta-fit (`54` weights) | `+ < 1 ms` softmax gating overhead | End-to-end joint attribution (`263.9 ms`) | Real-world deployment with cold-start students, missing logs, & advisor triage |

- **OULAD Calibration Benefit**: On `N=32,593` OULAD early warning, `HAUS-SAPFS` adds zero meaningful inference overhead while cutting Expected Calibration Error (`ECE`) by **42%–65%** compared to unconstrained Logistic stacking (`0.0167` vs `0.0485` at Week 8), ensuring risk probability alerts match empirical institutional failure frequencies.
