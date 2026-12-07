# Hybrid & Temporal Explainability Report (TreeSHAP + Integrated Gradients + Joint HAUS Attribution)

## 1. Resolving the Explainability Gap Across Modalities

In Phase I, `explainability_agent.py` applied `TreeSHAP` strictly over the 4 tree learners weighted linearly by Ridge coefficients, leaving the temporal `BiLSTM-Attention` branch (which carries ~`33%` of ensemble voting weight on SAPFS) unexplained. Phase II closes this gap with two complementary methods in `ml_service/run_hybrid_explainability_and_subgroups.py`:
1. **Mask-Aware Temporal Integrated Gradients (IG, 50 midpoint steps via `tf.GradientTape`)** on `bilstm_attention_v3.keras` across `(T = 4 timesteps, F = 31 features)` for a stratified `N = 200` student sample.
2. **End-to-End HAUS Perturbation Attribution (`N = 60`)**, which captures nonlinear softmax gating shifts $\partial w_m(x) / \partial x_j$ in addition to base-model output shifts, cross-checked against additive linear hybrid attribution ($\sum_{m \in \text{trees}} w_m(x)\phi_m^{\text{SHAP}} + w_{\text{BiLSTM}}(x) \sum_t \phi_t^{\text{IG}}$).

## 2. Temporal Verification & Faithfulness Metrics (`hybrid_explainability_fidelity.csv`)

| Verification Check | Observed Result | Technical Interpretation |
|---|---:|---|
| **IG Completeness Error (Mask-Aware Training-Mean Base)** | **MAE `0.00152` SGPA** (Max `0.01323`) | Satisfies the Integrated Gradients completeness axiom ($\sum \text{IG} \approx f(x) - f(b)$) with `< 0.2%` error. |
| **IG Completeness Error (Zero Baseline)** | MAE `0.75348` SGPA | Exposes a critical subtlety: Keras `Masking(mask_value=0.0)` triggers zero-masking discontinuities when interpolating from a raw `0.0` baseline; keeping padded steps masked and interpolating active steps from the training mean solves this completely. |
| **Background Sensitivity (Mean vs Zero Base Rank)** | **Spearman `rho = 0.9980`**, **Top-10 Jaccard `1.0000`** | Global feature ranking is practically invariant to baseline choice despite raw magnitude offset from masking. |
| **Temporal Step Occlusion Concordance** | **Spearman `rho = 0.7212`** | Strong monotonic agreement between 50-step temporal IG and direct timestep occlusion perturbations. |
| **End-to-End HAUS vs Additive Hybrid Attribution** | **Spearman `rho = 0.9213`**, MAE `0.0090` | Linear TreeSHAP + Temporal IG preserves exact ordering for 92%+ of feature attributions while costing `96.43 ms/sample` vs `263.87 ms/sample` for joint nonlinear perturbation. |

## 3. Temporal Feature & Recency Attribution (`temporal_explainability_results.csv`)

Top drivers ranked by Mask-Aware Mean `|IG|`:
1. **`performance_delta` (`0.2446`)**: `t-3: 0.0101 -> t-2: 0.0291 -> t-1: 0.0610 -> t: 0.1444` (exponential recency weighting).
2. **`sgpa` (`0.1680`)**: `t-3: 0.0065 -> t-2: 0.0181 -> t-1: 0.0421 -> t: 0.1013`.
3. **`avg_internal_marks` (`0.1471`)**: `t-3: 0.0194 -> t-2: 0.0252 -> t-1: 0.0429 -> t: 0.0596`.
4. **`avg_quiz_score` (`0.1038`)**: `t-3: 0.0118 -> t-2: 0.0190 -> t-1: 0.0275 -> t: 0.0455`.
5. **`cgpa` (`0.0957`)**: `t-3: 0.0060 -> t-2: 0.0101 -> t-1: 0.0218 -> t: 0.0577`.

## 4. Individual Student Case Studies (`explainability_subgroups_summary.json`)

- **Case A — Student `#654` (Semester 2 Early At-Risk, True Next SGPA `4.52`, HAUS Pred `4.717`)**:
  - Softmax Gating: `BiLSTM-Attention 0.3795`, `CatBoost 0.1790`, `LightGBM 0.1488`, `XGBoost 0.1478`, `RF 0.1448`.
  - Top Joint Drivers: `sgpa (-0.6520)`, `academic_health (-0.3216)`, `cgpa (-0.1735)`, `avg_internal_marks (-0.1636)`, `performance_delta (-0.0807)`. Temporal IG heatmap confirms exact `0.0000` attribution on padded positions `t-3, t-2` and negative recency accumulation on `t-1 -> t` (`sgpa`: `-0.0768 -> -0.1880`; `academic_health`: `-0.0684 -> -0.2647`).
- **Case B — Student `#471` (Semester 4 Mature Solid Performer, True `7.60`, HAUS Pred `7.112`)**:
  - Softmax Gating: `BiLSTM-Attention 0.3335`, `LightGBM 0.1793`, `CatBoost 0.1777`, `RF 0.1595`, `XGBoost 0.1501`.
  - Compensating Joint Drivers: positive prior `sgpa (+0.1596)` and `academic_health (+0.0629)` offset by low current internal assessment (`avg_internal_marks: -0.1018`) and assignment slip (`-0.0183`).
