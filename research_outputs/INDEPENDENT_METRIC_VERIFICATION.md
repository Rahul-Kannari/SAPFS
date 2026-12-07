# Independent Metric & Split-Leakage Verification Report

## 1. Execution Summary
- **Verification Script**: `verify_research_results.py` (`exit 0`, status: `ALL_INDEPENDENT_CHECKS_PASSED`)
- **Reproducibility Manifest**: `research_outputs/REPRODUCIBILITY_MANIFEST.json` (git commit `c1bec6af0043f99556c36cb6c6accf2d9630243d`, Python `3.12.0`, NumPy `2.4.6`, Pandas `3.0.3`, Windows 11 Intel64)

## 2. Structural & Leakage Checks Passed
1. **Strict Zero Student-ID Overlap (SAPFS Seed 42)**:
   - OOF Train (`N = 9,793`), Calibration (`N = 2,100`), Test (`N = 2,107`)
   - Overlap Train ∩ Test = **`0`**; Train ∩ Cal = **`0`**; Cal ∩ Test = **`0`**.
2. **HAUS Convex Simplex Constraints**:
   - Minimum observed gating weight = **`0.11754` (`>= 0`)**
   - Maximum deviation from `sum_m w_m(x) = 1.0` = **`2e-05`**.
3. **Artifact Integrity (SHA-256)**:
   - Verified SHA-256 digests recorded for all persisted v3 artifacts (`xgboost_v3.pkl`, `lightgbm_v3.pkl`, `catboost_v3.pkl`, `random_forest_v3.pkl`, `bilstm_attention_v3.keras`, `fe_pipeline_v3.pkl`) and external OULAD tables (`studentInfo.csv`, `studentAssessment.csv`, `studentRegistration.csv`).

## 3. Independently Recalculated Metrics vs Reported CSVs

| Dataset / Metric Check | Independently Recomputation (`verify_research_results.py`) | Reported CSV Value | Max Discrepancy |
|---|---|---|---|
| **HAUS-SAPFS MAE (Seed 42)** | `0.4648` | `0.4648` (`adaptive_ablation_results.csv`) | `0.0000` |
| **HAUS-SAPFS RMSE / R² (Seed 42)** | `0.5902` / `0.6954` | `0.5902` / `0.6954` | `0.0000` |
| **HAUS-SAPFS Tol ±0.50 / ±1.00** | `0.6170` / `0.9188` | `0.6170` / `0.9188` | `0.0000` |
| **HAUS-SAPFS At-Risk F1 / ROC-AUC / Brier** | `0.7131` / `0.9152` / `0.0939` | `0.7131` / `0.9152` / `0.0939` | `0.0000` |
| **Fixed Stacking-5 MAE / R² / F1** | `0.4648` / `0.6954` / `0.7097` | `0.4648` / `0.6954` / `0.7097` | `0.0000` |
| **Fixed vs Norm Conformal 90% Cov** | `0.9136` / `0.9122` | `0.9136` / `0.9122` (`conformal_comparison.csv`) | `0.0000` |
| **Normalized Conformal 95% Cov** | `0.9549` | — (logged cleanly in test predictions) | `<= 0.0001` |
| **OULAD Week 8 Chrono HAUS (`N=17,102`)** | F1 `0.7911` / AUC `0.8769` / Brier `0.1412` | F1 `0.7911` / AUC `0.8769` / Brier `0.1412` | `0.0000` |
| **OULAD Week 8 Chrono Stack5 (`N=17,102`)** | F1 `0.7933` / AUC `0.8775` / Brier `0.1447` | F1 `0.7933` / AUC `0.8775` / Brier `0.1447` | `0.0000` |
