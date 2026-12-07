# Novelty, Contributions & Scope Statement (`HAUS-SAPFS`)

This document explicitly classifies each component of **SAPFS / HAUS-SAPFS (History-Adaptive and Uncertainty-Aware Hybrid Stacking for Academic Performance Forecasting)** into **proposed research contributions** vs **incremental engineering/integration contributions**, strictly avoiding unsupported claims of being the "first system of its kind."

---

## 1. Proposed Technical Contributions (Subject to Phase 3 Experimental Verification)

1. **History-Adaptive & Disagreement-Aware Hybrid Gating (`w_m(x)` over Tree + BiLSTM-Attention OOF Experts):**
   - *Closest Related Work:* `Xiao et al. (2026)` (static Ridge stacking with CORAL+MMD cross-domain weighting), `Li et al. (2026)` (static PCA-augmented stacking), and general dynamic neural ensemble / Mixture-of-Experts gating (`Alam et al. 2019`).
   - *Specific Technical Advance:* Learns regularized non-negative simplex weights $w_m(x) = \text{softmax}(g_m(z_{\text{meta}}(x)))$ strictly from out-of-fold base predictions $f_m(x)$ and causal meta-features $z_{\text{meta}}(x)$ (observed semester count, historical completeness, performance volatility, attendance trend, momentum, and ensemble disagreement $D(x)$), enabling individual predictions to adaptively shift weight between GBDT/RF experts and the masked `BiLSTM-Attention` temporal model as student history grows.
   - *Empirical Criterion:* Must be compared identically across 5 seeds and Protocols B/C/E against fixed `stacking_5`; if it does not improve MAE/calibration cleanly, any null/mixed finding will be transparently reported.

2. **Normalized Heteroscedastic Conformal Intervals Coupled with Disagreement-Aware Triage:**
   - *Closest Related Work:* `Muresan et al. (2026)` (classification conformal sets on OULAD), `El-Masry et al. (2026)` (split conformal + isotonic SVC), and `Wu et al. (2026)` (selective prediction abstention + Top-x% alerting without conformal prediction).
   - *Specific Technical Advance:* Combines out-of-fold base disagreement $D(x)$, history sparsity, and residual variability into a strictly training-estimated uncertainty scale $\sigma(x)$ to compute normalized calibration scores $s_i = |y_i - \hat{y}_i| / \sigma(x_i)$, tightening intervals for consistent high-agreement students while widening intervals for volatile or incomplete histories and routing ambiguous predictions into explicit manual-assessment triage instead of blind threshold classification.

3. **Decomposed Hybrid Explainability Across Tabular + Sequence + Gating Branches:**
   - Integrates linearity-exact `TreeSHAP` (4 tree experts), **Integrated Gradients & temporal perturbation attribution** over `BiLSTM-Attention` timesteps (1 to 4 semesters / weekly OULAD bins), and explicit end-to-end perturbation accounting for input-dependent adaptive gating shifts (explicitly labeled approximate where non-additive).

---

## 2. Incremental & Engineering Integration Contributions

- **Leakage-Free Multi-Protocol Pipeline + Reproducibility Checker (`verify_research_results.py`):** Fold-internal imputation/scaling, student-disjoint + chronological + rolling-origin evaluation, dual external benchmarks (`UCI` regression + `OULAD` multi-stage early warning), and bitwise-hash / prediction-level third-party verification.
- **Full-Stack Deployment Readiness:** Eight specialized microservices (`FeatureEngineering`, `EnsemblePrediction`, `Optimization`, `RiskWarning`, `Explainability`, `Recommendation`, `Forecasting`, `Advisor`) with FastAPI REST APIs, PostgreSQL persistence, React dashboards, and sub-500 ms P95 latency — an applied engineering integration rather than a standalone algorithmic novelty.

---

## 3. Explicit Scope & Non-Claims

- Adaptive conformal calibration on longitudinal student cohorts carries **repeated within-student observations**; therefore, exchangeability holds cleanly at the student-cluster calibration level or approximately across semesters, and **exact distribution-free guarantees are explicitly NOT claimed under chronological distribution shift**.
- Decisions produced by the uncertainty-aware review policy measure recall/workload/selective risk trade-offs retrospectively; **real-world student outcome improvements cannot be claimed without a prospective controlled educational trial**.
