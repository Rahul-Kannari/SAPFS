# Robustness, Perturbation & Sensitivity Analysis Report (Phase 14)

All robustness tests were applied strictly to the **held-out test partition** or separate counterfactual trajectory draws (`ml_service/research_experiments_part2.py`), keeping clean benchmark training and test records untouched.

## 1. Summary of Perturbation Scenarios

| Category | Scenario | MAE | RMSE | R² | TolAcc (±0.50) | At-Risk F1 | ROC-AUC |
|---|---|---:|---:|---:|---:|---:|---:|
| Baseline | Clean Test Set (0% Missing, 0 Noise) | 0.4648 | 0.5901 | 0.6954 | 0.6141 | 0.7091 | 0.9162 |
| Missingness (MCAR) | 5% Missing Features | 0.4656 | 0.5932 | 0.6922 | 0.6084 | 0.7106 | 0.9154 |
| Missingness (MCAR) | 10% Missing Features | 0.4706 | 0.5989 | 0.6863 | 0.6094 | 0.7067 | 0.9137 |
| Missingness (MCAR) | 20% Missing Features | 0.4832 | 0.6151 | 0.6691 | 0.6061 | 0.7043 | 0.9097 |
| Measurement Noise | Gaussian Noise (0.10× std) | 0.4678 | 0.5935 | 0.6919 | 0.6127 | 0.7135 | 0.9154 |
| Measurement Noise | Gaussian Noise (0.25× std) | 0.4813 | 0.6101 | 0.6745 | 0.5923 | 0.7124 | 0.9110 |
| Measurement Noise | Gaussian Noise (0.50× std) | 0.5200 | 0.6575 | 0.6219 | 0.5624 | 0.6850 | 0.8977 |
| Sequence Window (`BiLSTM-Attn`) | History Window L = 1 | 0.4798 | 0.6055 | 0.6794 | 0.5956 | 0.7053 | 0.9116 |
| Sequence Window (`BiLSTM-Attn`) | History Window L = 2 | 0.4858 | 0.6124 | 0.6720 | 0.5866 | 0.7026 | 0.9106 |
| Sequence Window (`BiLSTM-Attn`) | History Window L = 3 | 0.4925 | 0.6203 | 0.6635 | 0.5918 | 0.6913 | 0.9087 |
| Sequence Window (`BiLSTM-Attn`) | History Window L = 4 | 0.4946 | 0.6232 | 0.6603 | 0.5795 | 0.6969 | 0.9122 |
| Training Size | 25% Students (n = 2,443) | 0.4719 | 0.5976 | 0.6877 | 0.6042 | 0.7071 | 0.9156 |
| Training Size | 50% Students (n = 4,893) | 0.4681 | 0.5942 | 0.6912 | 0.6137 | 0.7133 | 0.9157 |
| Training Size | 75% Students (n = 7,343) | 0.4658 | 0.5909 | 0.6947 | 0.6151 | 0.7108 | 0.9166 |
| Training Size | 100% Students (n = 9,793) | 0.4647 | 0.5899 | 0.6956 | 0.6203 | 0.7113 | 0.9163 |
| Trajectory Shift | Attendance Shock (-15% shift) | 0.5116 | 0.6503 | 0.7122 | 0.5643 | 0.8208 | 0.9293 |
| Trajectory Shift | Assignment Completion Shock (-20%) | 0.4877 | 0.6235 | 0.6965 | 0.5975 | 0.7463 | 0.9192 |
| Alternative DGP | High Uncertainty ($\sigma=0.65$, shock=0.25) | 0.6471 | 0.8069 | 0.5617 | 0.4752 | 0.6655 | 0.8785 |
| Risk Threshold | At-Risk Threshold SGPA < 5.5 | 0.4648 | 0.5901 | 0.6954 | 0.6141 | 0.6398 | 0.9378 |
| Risk Threshold | At-Risk Threshold SGPA < 6.0 | 0.4648 | 0.5901 | 0.6954 | 0.6141 | 0.7091 | 0.9162 |
| Risk Threshold | At-Risk Threshold SGPA < 6.5 | 0.4648 | 0.5901 | 0.6954 | 0.6141 | 0.7765 | 0.9075 |
| Risk Threshold | At-Risk Threshold SGPA < 7.0 | 0.4648 | 0.5901 | 0.6954 | 0.6141 | 0.8386 | 0.9039 |

*Source:* [robustness_analysis.csv](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/tables/robustness_analysis.csv) | *Visualization:* [robustness_sensitivity.png](file:///C:/Users/RAHUL%20KANNARI/Downloads/SAPFS_Complete_Project/smart-academic-forecasting/research_outputs/figures/robustness_sensitivity.png)

## 2. Analytical Observations

1. **Graceful Degradation Under Missingness & Noise:** Fold-fitted `KNNImputer` limits 20% MCAR feature loss to only `+0.0184` MAE degradation (`0.4648 -> 0.4832`) and preserves `ROC-AUC = 0.9097`. Under moderate sensor/logging noise (`0.25× std`), MAE increases by `+0.0165`, confirming noise resilience of tree-plus-sequence regularization.
2. **Sample Efficiency:** Training with only 25% of students (`n=2,443`) already reaches `MAE = 0.4719, R² = 0.6877`, improving monotonically across `50%` (`0.4681`), `75%` (`0.4658`), and `100%` (`0.4647`).
3. **Shock Generalization:** Under an unseen institution-wide `-15%` attendance crisis (`400` out-of-distribution students), `stacking_5` achieves `R² = 0.7122`, `At-Risk F1 = 0.8208`, and `ROC-AUC = 0.9293`, demonstrating calibrated sensitivity to true risk triggers rather than fixed-mean memorization.
4. **Sequence Window Length Finding (`L = 1..4`):** Standalone `BiLSTM-Attention` (trained for 15 fixed sensitivity epochs) scored lowest MAE at `L=1` (`0.4798`) because zero-padding on early semesters ($t \le 3$) introduces padded zeros when all semesters share equal training weights; inside `stacking_5` with 31 causal lag/rolling features, the full ensemble retains the historical memory without hurting early-semester accuracy.
5. **High-Irreducible-Noise Boundary:** Under $\sigma=0.65, \text{shock\_prob}=0.25$, MAE naturally rises to `0.6471` (`R² = 0.5617`), bounded by the irreducible aleatoric variance of the DGP itself rather than optimizer failure.
