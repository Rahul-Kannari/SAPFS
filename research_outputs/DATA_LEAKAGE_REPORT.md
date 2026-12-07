# Data Leakage Audit & Remediation Report (Phase 3)

## 1. Identified Leakage Vectors in Original Codebase

| Vector ID | Source Location | Mechanism of Leakage | Impact on Original Results | Remediation Implemented |
|---|---|---|---|---|
| **L1** | `ml_service/train_ensemble.py` (L135, L142) | `FeatureEngineeringAgent.run(df, fit=True)` (`KNNImputer`) and `StandardScaler().fit_transform(X)` fitted on the **entire 14,000-row dataset before `train_test_split`**. | Test-set mean, variance, and nearest-neighbor imputation distributions leaked into training features. | Imputer and scaler are now strictly fitted ONLY inside training partitions (`fit=True`) and applied via `.transform()` (`fit=False`) on validation, test, and live inference. |
| **L2** | `ml_service/train_ensemble.py` (L144), `forecasting_agent.py` (L75) | Row-level `train_test_split` randomly divided semester records of the **same student** across train and test splits. | Models memorized student-specific latent trajectories (`ability`, `diligence`), inflating Protocol A vs Protocol B performance. | Replaced with `GroupShuffleSplit` (Protocol B) and `GroupKFold` (Protocol D) keyed on `student_id`, plus chronological cutoffs (Protocols C & E). |
| **L3** | `ml_service/train_ensemble.py` (L59, L87) | `prev_cgpa` was assigned `cumulative_sgpa` *after* incorporating current semester `sgpa`, making `prev_cgpa == cgpa` identically. | Current-semester state leaked into an attribute labeled as prior cumulative GPA. | `prev_cgpa` is now computed strictly over semesters $1 \dots t-1$ (NaN at $t=1$), distinct from `cgpa` ($1 \dots t$). |
| **L4** | `ml_service/agents/feature_engineering_agent.py` (L149–152) | `generate_sequences()` paired `feats[i:i+seq_len]` with `tgts[i+seq_len]`, shifting the target by +1 extra semester (skipping a horizon) and generating unaligned sample counts (6,000 vs 14,000). | BiLSTM trained on a mismatched horizon and excluded from OOF stacking. | Aligned `feats[max(0, pos-seq_len+1):pos+1]` to `tgts[pos]` ($t \to t+1$) via causal left zero-padding and `Keras Masking`. |
| **L5** | `ml_service/agent_orchestrator.py` (L65) & `test_models.py` (L116–124) | Live inference refitted `fe_agent` on 1-row DataFrames (`StandardScaler` skipped); `test_models.py` refitted a fresh scaler on the test cohort. | Training/inference distribution mismatch. | Persisted `fe_pipeline_v3.pkl` (`KNNImputer` + `StandardScaler` + exact `fitted_features`) loaded and applied identically during testing and live API inference. |
| **L6** | `ml_service/train_ensemble.py` (L174–180) | `y_risk_prob` indexed raw unshuffled `df.iloc[i]` after `train_test_split` shuffled rows. | Risk classifier trained on wrong student labels. | Risk labels are now derived strictly from the aligned training split rows. |

---

## 2. Automated Leakage Detection Test Suite

Implemented in `backend/tests/test_leakage.py` (6 deterministic unit tests, all passing via `pytest`):
1. `test_student_level_split_zero_overlap`: Verifies $|S_{\text{train}} \cap S_{\text{val}}| = |S_{\text{train}} \cap S_{\text{test}}| = |S_{\text{val}} \cap S_{\text{test}}| = 0$.
2. `test_unfitted_transform_raises`: Confirms `FeatureEngineeringAgent.transform()` raises `RuntimeError` if called prior to training-fold fitting.
3. `test_fold_preprocessing_zero_test_leakage`: Mutates test features by extreme constants (`sgpa=999.0`, `attendance_pct=-500.0`) and asserts training `scaler.mean_` and transformed training arrays remain bit-for-bit invariant.
4. `test_sequence_causal_alignment_and_no_future_leakage`: Mutates future semesters ($s > 4$) and asserts sequence inputs and engineered features at cutoffs $t \le 4$ remain identical.
5. `test_no_target_in_features`: Confirms `next_sgpa` is excluded from `CANONICAL_FEATURES` and `feature_names` (`len == 31`).
6. `test_prev_cgpa_strictly_before_current_semester`: Confirms `prev_cgpa` at $t=1$ is `NaN` and at $t=3$ equals $\frac{1}{2}(\text{SGPA}_1 + \text{SGPA}_2)$ excluding $\text{SGPA}_3$.
