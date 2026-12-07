# AI Coding & Research Assistance Usage Record

**Project**: Smart Academic Performance Forecasting System (SAPFS) — Phase I & Phase II Enhancements  
**Purpose**: Transparent IEEE / Academic Disclosure of AI Assistance and Human Verification Boundaries  

## 1. Scope of AI Assistance
- **Code & Experiment Orchestration**: AI coding assistants were used to refactor legacy data-leakage scripts (`GroupKFold`, fold-isolated imputation/scaling), implement modular components (`ml_service/agents/haus_stacking_agent.py`, `NormalizedConformalRegressor`, `UncertaintyAwareReviewPolicy`), write experiment runners (`run_phase2_research.py`, `run_oulad_validation.py`, `run_reproduced_sota.py`, `run_hybrid_explainability_and_subgroups.py`), create the 25-figure plotting suite (`generate_all_25_figures.py`), and resolve frontend/backend consistency checks.
- **Verification & Fact-Checking**: Every bibliographic citation in `VERIFIED_REFERENCES.bib` was verified via programmatic queries to Crossref and OpenAlex APIs (5 open-access full texts downloaded and read directly under `research_outputs/logs/oa_papers/`). Every metric reported in markdown reports and manuscripts was verified programmatically against CSV outputs via `verify_research_results.py`.

## 2. Explicit Human / Author Scientific Integrity Guarantees
- **Zero Synthetic Metric Fabrication**: All Phase I (`v3`) and Phase II results reflect genuine model execution on deterministic seeds (`42, 123, 2026, 2027, 3407`) and unaltered OULAD UCI `#349` public CSV archives (SHA-256 digests recorded in `REPRODUCIBILITY_MANIFEST.json`).
- **Honest Negative Result Reporting**: Null or negative results—specifically global point-MAE parity between HAUS-SAPFS (`0.4756`) and Fixed Ridge Stacking (`0.4753`), negative disagreement-error correlation (`rho = -0.0377`), chronological conformal under-coverage (`86.0%`), and the OULAD `4.6%` gender ROC-AUC gap—were preserved verbatim without cherry-picking or tuning on test data.
