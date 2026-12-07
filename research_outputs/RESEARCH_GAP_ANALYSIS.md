# Research Gap Analysis (Phase 6)

Grounded in **30 API-verified publications** (`22` from `2024–2026`, `8` foundational `2008–2023`; [REFERENCE_VERIFICATION.csv](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/REFERENCE_VERIFICATION.csv), [VERIFIED_REFERENCES.bib](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/VERIFIED_REFERENCES.bib)), including **5 full-text open-access inspections** (`Omarbekova et al. 2026`, `Wu et al. 2026`, `Kalita et al. 2025`, `Kaushal & Mall 2025`, `Villar & Velini de Andrade 2024`).

---

## 1. What Recent Researchers Have Already Achieved

1. **Stacking Ensembles Improve Tabular Discrimination:** Recent EDM papers (`Hermaliani et al. 2026`, `Yermek et al. 2026`, `Tao et al. 2024`, `Xiao et al. 2026`, `Li et al. 2026`) combine tree-based or margin learners (`RF`, `XGBoost`, `LightGBM`, `ET`, `SVM`) with linear Logistic/Ridge meta-learners, reporting higher accuracy and F1 stability than standalone models.
2. **Temporal & Dual-Stream Deep Learning Captures Course Dynamics:** `Omarbekova et al. (2026)` combine BiLSTM + Temporal Attention over 36 weekly OULAD steps with a static MLP (`ROC-AUC=0.95`); `Chen et al. (2026)` apply multi-head attention BiLSTM for OBE regression (`R²=0.8147`); `Sun et al. (2026)` and `Kaushal & Mall (2025)` quantify Week 2–20 cutoff curves on OULAD.
3. **Probability Calibration, Conformal Uncertainty, & Selective Triage Are Emerging:** `Wu et al. (2026)` demonstrate Platt sigmoid calibration, bootstrap fairness auditing, and Top-x% vs confidence-based abstention on OULAD; `Muresan et al. (2026)` apply Temperature/Dirichlet scaling and Conformal Prediction to 4-class OULAD outcomes; `El-Masry et al. (2026)` combine isotonic calibration, split conformal prediction, SHAP, and graph refinement.
4. **SHAP Explainability Is Now Standard on Tree & Hybrid Models:** `Kalita et al. (2025)`, `Prasanth et al. (2025)`, and `Villar & Velini de Andrade (2024)` use SHAP for global and local factor rankings.

---

## 2. Unresolved Limitations & Research Gaps Across Literature

Cross-referencing [STATE_OF_THE_ART_COMPARISON.csv](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/STATE_OF_THE_ART_COMPARISON.csv) exposes **five concrete methodological gaps** that remain open simultaneously:

1. **Static Meta-Combination Weights Across Heterogeneous Student Histories:** Existing educational stacking frameworks (`Xiao et al. 2026`, `Li et al. 2026`, `Hermaliani et al. 2026`, `Yermek et al. 2026`, and our v3 fixed Ridge stack) assign **globally constant weights** across all students. As our Phase II gap inspection highlights and `Kaushal & Mall (2025)` observe cleanly on Week 2 vs Week 20 OULAD snapshots, tabular/static learners dominate when history is sparse or noisy (`t = 1`), whereas recurrent attention gains value as multi-semester/multi-week sequences accumulate (`t >= 4`). No verified 2024–2026 EDM stacking study dynamically gates GBDT and temporal neural experts conditioned on history length, data completeness, and base-model disagreement.
2. **Split-Conformal Uniform Widths Ignore Student Heterogeneity & Disagreement:** `Muresan et al. (2026)` and `El-Masry et al. (2026)` apply standard unweighted split conformal prediction (`|y - ŷ|` or class nonconformity), producing constant interval widths in regression that cannot widen for high-volatility, incomplete-history, or high-disagreement students (`D(x)`), nor tighten for stable high-agreement trajectories.
3. **Tree + Deep Sequence Hybrids Rarely Fuse via Leakage-Free Out-of-Fold Stacking:** Studies either fuse deep representations end-to-end without GBDT (`Omarbekova et al. 2026` MLP+BiLSTM), compare trees vs LSTM separately (`Kaushal & Mall 2025`, `Kalita et al. 2025`), or stack trees only (`Wu et al. 2026`, who explicitly note in Section "Conclusion" that integrating temporal sequence models with calibrated tree pipelines remains future work).
4. **Fragmented Explainability Across Hybrid Branches:** `Kalita et al. (2025)` run SHAP over tabularized single-step tensors (`time_steps=1`); `Omarbekova et al. (2026)` inspect temporal attention weights without tabular feature Shapley values; tree-SHAP pipelines cannot attribute the temporal neural branch or input-dependent gating shifts in an adaptive ensemble.
5. **Prevalent Evaluation Pitfalls & Single-Dataset Reliance:** Several recent papers (`Kalita et al. 2025`, `Tao et al. 2024`, `Hermaliani et al. 2026`, `Villar & Velini de Andrade 2024`) omit student-disjoint chronological protocols, leak SMOTE/resampling or single-step reshaping, or report single-cohort evaluations without external real-world longitudinal validation.

---

## 3. Targeted Contribution Positioning of `HAUS-SAPFS`

`HAUS-SAPFS` directly targets Gaps 1–5 by unifying:
1. **History-Adaptive & Disagreement-Aware Softmax Gating (`w_m(x)`):** Learned strictly on out-of-fold base predictions using history completeness, semester count, volatility, momentum, and ensemble disagreement `D(x)` (tested empirically against fixed Ridge stacking — negative results preserved if adaptive gating ties or underperforms on any metric).
2. **Heteroscedastic Normalized Conformal Intervals + Multi-Criteria Review Policy:** Normalizes residuals by a training-estimated local difficulty scale $\sigma(x)$ integrating base-model disagreement and history sparsity, feeding an uncertainty-aware triage policy (`Routine monitoring`, `Preventive academic support`, `Priority faculty review`, `Insufficient evidence — manual assessment required`).
3. **Dual-Dataset Real-World Validation (UCI Tabular + OULAD Multi-Cutoff Longitudinal) + Reproduced Competing Methods:** Fairly evaluates both tabular (`UCI Math/Portuguese`) and true temporal (`OULAD` Weeks 4, 8, 12 with strict student-disjoint and presentation splits) generalization alongside faithful reproductions of recent literature baselines.
4. **Complete Hybrid Explainability + Reproducibility Verification:** Pairs exact Ridge-linearized `TreeSHAP` with **Integrated Gradients / temporal perturbation** across historical semesters for `BiLSTM-Attention`, end-to-end perturbation checks for the nonlinear adaptive gate, and an independent `verify_research_results.py` checksum & recalculation suite.
