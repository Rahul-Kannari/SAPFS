# Research Problem Formulation & Objectives (Phase 4)

## 1. Formal Problem Definition: Next-Semester Academic Performance Forecasting

Let $\mathcal{I} = \{1, \dots, M\}$ denote a cohort of students observed longitudinally over discrete academic semesters $t \in \{1, \dots, T\}$. At prediction cutoff $t \in \{1, \dots, T-1\}$, only information observable up to and including semester $t$ is permitted.

### 1.1 Inputs & Causal History
- **Cutoff Feature Vector:** $\mathbf{x}_{i,t} \in \mathbb{R}^{d}$ ($d = 31$ verified causal attributes comprising academic assessments, behavioral LMS indicators, co-curricular engagement, and causal historical aggregates computed strictly from $\{1, \dots, t\}$).
- **Historical Sequence Tensor:** For configurable sequence horizon $L = 4$, the causal window is:
  $$\mathbf{X}_{i,t}^{(L)} = \big[\tilde{\mathbf{x}}_{i,\max(1, t-L+1)}, \dots, \tilde{\mathbf{x}}_{i,t}\big] \in \mathbb{R}^{L \times d}$$
  where early semesters ($t < L$) are left zero-padded and masked via `Keras Masking(mask_value=0.0)` so sequence length alignment is 1-to-1 with tabular observations without accessing future semesters $s > t$.
- **Forecast Horizon:** Primary horizon $h = 1$ (next semester $t+1$); extended multi-horizon evaluation $h \in \{1, 2, 3\}$ from cutoff $t = 4$ comparing Recursive vs. Direct Multi-Horizon forecasting.

### 1.2 Target Definitions & Explicit Scale Convention
- **Primary Scale:** Standardized **10.0-point SGPA/CGPA scale** ($\text{SGPA} \in [0.0, 10.0]$). Any 4.0-scale legacy DB records passed to live inference undergo an explicitly documented linear conversion ($\text{SGPA}_{10} = 2.5 \times \text{GPA}_4$); 4.0-scale and 10.0-scale values are never mixed silently inside model training or evaluation.
- **Continuous Regression Target:**
  $$y_{i,t} = \text{SGPA}_{i,t+1} \in [0.0, 10.0]$$
- **Binary Early-Warning At-Risk Target (Positive Class = At-Risk):**
  $$r_{i,t} = \mathbb{I}\big(\text{SGPA}_{i,t+1} < \tau\big), \quad \tau = 6.0$$
  (Sensitivity also evaluated across $\tau \in \{5.5, 6.0, 6.5, 7.0\}$.)
- **Decision Threshold & Risk Stratification:** Continuous forecasts and calibrated risk probabilities $p_{i,t} = \hat{P}(r_{i,t} = 1 \mid \mathbf{x}_{i,t}, \mathbf{X}_{i,t}^{(L)})$ map to four operational tiers: Safe ($p \le 0.30$), Moderate ($0.30 < p \le 0.60$), High ($0.60 < p \le 0.80$), and Critical ($p > 0.80$).
- **Prediction Uncertainty:** Distribution-free **Split Conformal Prediction intervals** $[\hat{y}_{i,t} - q_{1-\alpha}, \hat{y}_{i,t} + q_{1-\alpha}]$ calibrated on held-out validation residuals ($90\%$ and $95\%$ nominal coverage), paired with **Isotonic/Platt probability calibration** for Brier-minimized risk probabilities.
- **Missing-History Handling:** At $t=1$, prior semester fields (`prev_sgpa`, `prev_cgpa`) are natively missing (`NaN`) and imputed strictly using a fold-trained `KNNImputer(k=5)` (never leaking validation/test data); causal delta/volatility indicators default cleanly to `0.0`.

---

## 2. Research Questions

- **RQ1:** *Does the stacking ensemble outperform individual machine-learning models under leakage-free validation?*
- **RQ2:** *Does adding temporal modeling (BiLSTM with Attention) improve next-semester academic forecasting?*
- **RQ3:** *Which academic and behavioral features contribute most to the model predictions?*
- **RQ4:** *How effectively can the framework identify academically at-risk students ($\text{SGPA}_{t+1} < 6.0$)?*
- **RQ5:** *How robust is the framework under missing data, measurement noise, reduced history, limited training data, and changing academic trajectories?*
- **RQ6:** *What measurable operational benefits (automated explanation, risk stratification, personalized intervention) and computational latency costs arise from the 8-agent workflow compared to standalone model inference?*

---

## 3. Concrete Research Objectives

1. Eliminate all data leakage (global scaling, student-level overlap, target-derived features, misaligned sequence windows) and verify leakage-freedom via automated tests.
2. Benchmark 14 models (4 simple baselines, 5 classical/tree ML models, 3 deep sequence models, 4-model tree stacking, and 5-model hybrid stacking) across 5 validation protocols (Random Holdout, 5-Seed Student-Level Holdout, Chronological Holdout, 5-Fold GroupKFold, Rolling-Origin) and an independent real-world public benchmark (UCI Student Performance).
3. Quantify uncertainty via Split Conformal intervals and calibrated risk probabilities, and verify superiority via student-cluster statistical significance testing and 12-configuration ablation experiments.
4. Establish mathematically valid TreeSHAP + Ridge linear decomposition explanations and quantify the computational latency overhead of the multi-agent orchestration layer.
