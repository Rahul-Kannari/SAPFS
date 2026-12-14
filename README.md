# 🎓 Smart Academic Performance Forecasting System (SAPFS)

> **Final Year Project** | Computer Science Engineering | Batch 2021-2025
> 
> AI-powered academic analytics platform using Multi-Agent Stacking Ensemble (XGBoost, LightGBM, CatBoost, Random Forest, BiLSTM-Attention) with SHAP Explainability

[![Python](https://img.shields.io/badge/Python-3.12-blue)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.109-green)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.2-blue)](https://reactjs.org)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-blue)](https://postgresql.org)
[![Docker](https://img.shields.io/badge/Docker-ready-blue)](https://docker.com)
[![TolAcc ±1.0 SGPA](https://img.shields.io/badge/TolAcc_±1.0_SGPA-90.3%25-brightgreen)]()
[![R2 Score](https://img.shields.io/badge/R%C2%B2_Score-0.690_(5--Seed)-blue)]()

---

## 🚀 Quick Start

### Option 1: Docker (Self-Contained Compose Stack)
```bash
# Navigate to Docker deployment directory
cd deployment/docker

# Configure required secrets (never commit .env!)
cp .env.example .env

# Build self-contained images, run Alembic schema migration (`migrate` service), and start stack
docker compose up -d --build

# Optional: load demo starter accounts on an empty fresh database (safe/idempotent, skipped if non-empty)
docker compose --profile seed run --rm seed

# App runs at (HTTP ingress via Nginx reverse proxy; PostgreSQL & Redis stay internal):
# Application (SPA + API proxy): http://localhost
# Direct Backend API & Docs:       http://127.0.0.1:8000/api/docs
```

### Option 2: Local Development

**Backend (Python 3.12 locally / 3.11 in Docker & CI):**
```bash
cd backend
py -3.12 -m venv venv
.\venv\Scripts\activate          # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt

# Create .env file from template and configure DATABASE_URL, DATABASE_SYNC_URL, REDIS_URL, SECRET_KEY, JWT_SECRET_KEY
cp .env.example .env

# Initialize a fresh database cleanly via Alembic (applies all 22 tables + 2 views)
alembic upgrade head

# Optional idempotent demo seed (skips cleanly if users/students already exist)
python -m app.db.seed_loader

# NOTE FOR EXISTING UN-STAMPED DATABASES:
# If a pre-existing database lacks `alembic_version`, `alembic upgrade head` aborts safely.
# Verify schema parity and take a pg_dump backup first, then manually run:
#   alembic stamp 0001_baseline_schema

# Start backend (conservative 1-worker ML inference default)
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Run full backend security, DB, migration, prediction & data-leakage test suite
.\venv\Scripts\python.exe -m pytest tests/ -v --tb=short
```

**Frontend:**
```bash
cd frontend
npm install
npm start         # runs on http://localhost:3000
```

**Machine Learning Service & Research Validation Suite:**
```bash
# Run from repository root using the Python 3.12 environment:
.\backend\venv\Scripts\python.exe ml_service\train_ensemble.py
.\backend\venv\Scripts\python.exe ml_service\test_models.py

# Run full leak-free multi-seed benchmark, ablations, SHAP & UCI validation (Phase I):
.\backend\venv\Scripts\python.exe ml_service\run_research_suite.py --mode research

# Run Phase II HAUS-SAPFS, OULAD external validation, SOTA reproduction, XAI & verify:
.\backend\venv\Scripts\python.exe ml_service\run_phase2_research.py --mode research
.\backend\venv\Scripts\python.exe ml_service\run_oulad_validation.py
.\backend\venv\Scripts\python.exe ml_service\run_reproduced_sota.py
.\backend\venv\Scripts\python.exe ml_service\run_hybrid_explainability_and_subgroups.py
.\backend\venv\Scripts\python.exe ml_service\generate_all_25_figures.py
.\backend\venv\Scripts\python.exe verify_research_results.py
```

---

## 📁 Project Structure

```
smart-academic-forecasting/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── endpoints/          # v1 FastAPI routes (auth, students, predictions, dashboard, academic_records, reports)
│   │   │   └── v2/endpoints/agents.py  # 8-agent orchestration, evaluation, export & predict-v2 routes
│   │   ├── core/                   # config.py, security.py, dependencies.py
│   │   ├── db/database.py          # AsyncPG + SQLAlchemy 2.0 connection
│   │   ├── models/                 # ORM models (models.py, advanced_models.py)
│   │   ├── schemas/schemas.py      # Pydantic request/response schemas
│   │   ├── ml/pipelines/prediction_pipeline.py  # Legacy v1 prediction compatibility pipeline
│   │   └── main.py                 # FastAPI entrypoint
│   ├── tests/                      # pytest suite (test_auth, test_leakage, test_predictions, test_students)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── LoginPage.jsx, DashboardPage.jsx, StudentsPage.jsx, PredictionsPage.jsx, AnalyticsPage.jsx
│   │   │   └── advanced/           # EvaluationDashboard.jsx, AIAgentsDashboard.jsx, RiskAnalytics.jsx, AdvisorChat.jsx, RecommendationPage.jsx
│   │   ├── components/shared/Layout.jsx  # App shell
│   │   ├── services/api.js         # Axios API client
│   │   └── store/authStore.js      # Zustand auth state
│   └── package.json
├── ml_service/
│   ├── agents/                     # 8 Autonomous ML Agents
│   │   ├── feature_engineering_agent.py  # Agent 1: 31 non-anticipatory features & padded sequences
│   │   ├── ensemble_prediction_agent.py  # Agent 2: 5-Model Hybrid Ridge Stacking + Conformal/Calibration
│   │   ├── haus_stacking_agent.py        # Phase II: History-Adaptive & Uncertainty-Aware Softmax Gating
│   │   ├── optimization_agent.py         # Agent 3: Leakage-free Optuna HPO
│   │   ├── risk_warning_agent.py         # Agent 4: 4-tier risk screening & Isolation Forest
│   │   ├── explainability_agent.py       # Agent 5: Ridge-linearized TreeSHAP attribution
│   │   ├── recommendation_agent.py       # Agent 6: Prescriptive intervention plans
│   │   ├── forecasting_agent.py          # Agent 7: Masked BiLSTM-Attention trajectory model
│   │   └── advisor_agent.py              # Agent 8: Conversational academic advisor
│   ├── models/                     # Persisted v3 weights (*_v3.pkl, bilstm_attention_v3.keras, evaluation_results_v3.json)
│   ├── evaluation/                 # Model evaluation, split/normalized conformal intervals & triage policy
│   ├── research/                   # LaTeX / Markdown publication exporters
│   ├── data_generator.py           # SAPFS-Longitudinal-v3 realistic DGP & perturbation tools
│   ├── agent_orchestrator.py       # Multi-agent central coordinator
│   ├── train_ensemble.py           # Leakage-free v3 training pipeline
│   ├── test_models.py              # Unseen cohort validation suite
│   ├── research_experiments_part1.py
│   ├── research_experiments_part2.py
│   ├── run_research_suite.py       # Phase I 5-seed, 5-protocol, ablation, SHAP & UCI runner
│   ├── run_phase2_research.py      # Phase II HAUS-SAPFS 5-seed, conformal stress & triage runner
│   ├── run_oulad_validation.py     # Real-world OULAD (UCI #349) Weeks 4/8/12 external runner
│   ├── run_reproduced_sota.py      # Fair local reproduction of 2025-2026 SOTA baselines
│   ├── run_hybrid_explainability_and_subgroups.py  # BiLSTM Integrated Gradients, joint HAUS XAI & fairness audit
│   └── generate_all_25_figures.py  # Exports all 25 PNG (300 DPI) + vector PDF publication figures
├── verify_research_results.py      # Independent prediction CSV metric recalculator & SHA-256 verifier
├── research_outputs/               # Tables/*.csv, figures/*, predictions/*.csv, configs & IEEE reports
├── database/
│   ├── migrations/                 # 001_initial_schema.sql, v2/002_advanced_features.sql
│   └── seeds/001_seed_data.sql
├── docs/
│   ├── SRS.md                      # Software Requirements Specification
│   └── PROJECT_DOCUMENTATION.md    # Technical architecture documentation
└── deployment/
    ├── docker/docker-compose.yml
    └── nginx/nginx.conf
```

---

## 🤖 Machine Learning Architecture

The system utilizes an **8-Agent Hybrid Stacking Ensemble Architecture** tuned via **Agent 3 (Optuna HPO)** and queried interactively via **Agent 8 (Academic Advisor Chat)**:

```
                      Student Academic & Behavioral Data
                                       │
                                       ▼
                     ┌───────────────────────────────────┐
                     │ Agent 1: Feature Engineering Agent│
                     │ ───────────────────────────────── │
                     │ • 31 Non-Anticipatory Features    │
                     │ • Fold-Safe KNNImputer & Scaler   │
                     └─────────────────┬─────────────────┘
                                       │
             ┌─────────────────────────┼─────────────────────────┐
             │                         │                         │
             ▼                         ▼                         ▼
      ┌──────────────┐          ┌──────────────┐          ┌──────────────┐
      │   XGBoost    │          │   LightGBM   │          │   CatBoost   │
      │ R² = 0.683   │          │ R² = 0.684   │          │ R² = 0.686   │
      └──────┬───────┘          └──────┬───────┘          └──────┬───────┘
             │                         │                         │
             │           ┌─────────────┴─────────────┐           │
             │           ▼                           ▼           │
             │    ┌──────────────┐            ┌──────────────┐   │
             │    │Random Forest │            │BiLSTM-Attn   │   │
             │    │ R² = 0.684   │            │ R² = 0.678   │   │
             │    └──────┬───────┘            └──────┬───────┘   │
             │           │                           │           │
             └───────────┼───────────────────────────┼───────────┘
                         │                           │
                         ▼                           ▼
            ┌──────────────────────────┐    ┌──────────────────────────┐
            │ Agent 2: Meta-Learner    │    │ Agent 7: BiLSTM Forecast │
            │ 5-Model Hybrid Stacking  │    │ Masked Sequence Model    │
            │ R² = 0.690, MAE = 0.476  │    │ Multi-Horizon Trajectory │
            └────────────┬─────────────┘    └────────────┬─────────────┘
                         │                               │
             ┌───────────┴───────────────────────────────┴───────────┐
             │                                                       │
             ▼                                                       ▼
┌──────────────────────────┐                               ┌──────────────────────────┐
│ Agent 4: Risk Detection  │                               │ Agent 5: Explainability  │
│ Safe / Moderate / High / │                               │ Ridge-Weighted TreeSHAP  │
│ Critical + IsoForest     │                               │ Local & Global Drivers   │
└────────────┬─────────────┘                               └─────────────┬────────────┘
             │                                                           │
             └───────────────────────────┬───────────────────────────────┘
                                         ▼
                           ┌──────────────────────────┐
                           │ Agent 6: Recommendations │
                           │ Tailored Student & HOD   │
                           │ Corrective Action Steps  │
                           └──────────────────────────┘
```

---

## 📈 Performance Metrics (Leak-Free 5-Seed Evaluation)

### 1. Regression & At-Risk Detection (`SAPFS-Longitudinal-v3`, Protocol B Student-Disjoint 5-Seed Mean ± SD)
*See [FINAL_RESEARCH_VALIDATION_REPORT.md](research_outputs/FINAL_RESEARCH_VALIDATION_REPORT.md) for full 14-model, 5-protocol, conformal, ablation, significance, and UCI external validation results:*

| Model | MAE (SGPA) | RMSE | R² Score | TolAcc (±1.0 SGPA) | At-Risk F1 (<6.0) | ROC-AUC |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Persistence Baseline** | 0.5208 | 0.6635 | 0.6327 | 87.66% | 0.7207 | 0.9205 |
| **XGBoost Regressor** | 0.4817 | 0.6162 | 0.6832 | 89.90% | 0.7170 | 0.9249 |
| **LightGBM Regressor** | 0.4815 | 0.6155 | 0.6838 | 89.99% | 0.7208 | 0.9245 |
| **CatBoost Regressor** | 0.4795 | 0.6132 | 0.6862 | 90.18% | 0.7217 | **0.9255** |
| **Random Forest** | 0.4819 | 0.6159 | 0.6835 | 90.04% | 0.7217 | 0.9250 |
| 🧠 **BiLSTM with Attention** | 0.4877 | 0.6212 | 0.6777 | 89.64% | **0.7267** | 0.9238 |
| 🏆 **5-Model Hybrid Ridge Stack** | **0.4763** | **0.6091** | **0.6904** | **90.31%** | **0.7292** | 0.9250 |

- **Mature Histories (`semester >= 4`, Seed 42):** `MAE = 0.4557, R² = 0.7030, TolAcc (±1.0) = 92.94%`
- **Split Conformal Coverage:** `91.12%` (nominal 90%) & `95.16%` (nominal 95%)
- **External Real-World UCI Math (`student-mat.csv`, 5-fold CV):** Tree Ridge Stack achieves `MAE = 0.9920/20, R² = 0.8878, ROC-AUC = 0.9732`

### 2. Phase II Research Enhancements — HAUS-SAPFS, OULAD Longitudinal Validation & Reproduced SOTA

- **HAUS-SAPFS (`ml_service/agents/haus_stacking_agent.py`)**: 5-seed Student-Disjoint `MAE = 0.4756 ± 0.0094, R² = 0.6910, TolAcc (±1.0 SGPA) = 90.30%, At-Risk F1 = 0.7276, ROC-AUC = 0.9252` (cold-start `L=1` sequence down-weighting `0.3121` vs `0.3920` at `L=2`; normalized conformal restores `90.84%` coverage under `20% MCAR` vs `88.99%` fixed split; uncertainty triage cuts missed at-risk `FNR` from `30.54%` to `12.38%`).
- **OULAD (`UCI #349`, `32,593` Enrollments, `28,785` Unique Students, CC BY 4.0)**: Strict non-anticipatory cutoffs with zero student overlap yield progressive **HAUS-SAPFS** early-warning performance: **Week 4** (`ROC-AUC 0.8468`), **Week 8** (`ROC-AUC 0.8864`, `ECE 0.0167` vs `0.0485` Fixed Logistic), **Week 12** (`ROC-AUC 0.9087`, `PR-AUC 0.9316`), and **`2013->2014` Chronological Transfer** (`N=17,102`, `Accuracy 0.7882`).
- **Fair Reproduced 2025–2026 SOTA (`reproduced_sota_comparison.csv`)**: Evaluated on identical student-disjoint splits without SMOTE leakage — outperforms adapted **Xiao et al. (2026)** (`0.4648 vs 0.4698` MAE), **Wu et al. (2026)** (`0.4738` MAE), **Kalita et al. (2025)** (`0.4743` MAE), and **Omarbekova et al. (2026)** (`OULAD ROC-AUC 0.8864 vs 0.8821`).
- **Hybrid Explainability (`TreeSHAP` + Mask-Aware 50-Step `Integrated Gradients`)**: Completeness error `0.00152 SGPA`; end-to-end joint vs linear hybrid attribution Spearman `rho = 0.9213`.
- **Independent Verification**: Run `python verify_research_results.py` to recalculate headline metrics from `research_outputs/predictions/*.csv` and verify SHA-256 hashes in [`REPRODUCIBILITY_MANIFEST.json`](research_outputs/REPRODUCIBILITY_MANIFEST.json).

---

## 📊 Dataset Strategy, Provenance & Constraints

Because large-scale proprietary university student transcripts cannot be collected publicly for an undergraduate project, **SAPFS intentionally separates operational backend storage, longitudinal benchmark modeling, and real-world external generalization** without artificially inflating database rows or fabricating institutional accuracy claims:

| Layer / Dataset | Source & Origin | Real / Synthetic / Derived | Unique Students vs. Records / Transitions | Scale & Operational Role |
|---|---|---|---|---|
| **Base Paper Operational CSV** (`student_performance_dataset.csv`) | Public Kaggle (`freshersstaff`, CC0) | **Synthetic (Base Paper Ref)** | **`2,000`** unique students (`2,000` snapshot rows, `10` cols) | Imported directly into PostgreSQL (`sapfs_db`: `2,002` `students`, `2,000` `student_performance_timeseries` rows) to power realistic full-stack CRUD & live multi-role UI without artificial row inflation. Empirically verified null predictive signal (`max |r| = 0.0108`). |
| **Operational Compatibility Adapter** (`agents.py::prepare_student_orchestrator_inputs`) | Transformed runtime adapter | **Derived Transformation** | Maps each DB student cleanly to `31`-feature v3 schema | Explicitly converts base-paper `4.0` `Prior_GPA` (`x 2.5 -> 10.0`) when `final_academic_performance` provenance is present (preserving strict `10.0` default for institutional records) and normalizes cumulative `LMS_Logins (5–299)` into weekly login frequency (`lms / 12`). |
| **Longitudinal Training & Eval Benchmark** (`SAPFS-Longitudinal-v3`) | `ml_service/data_generator.py` (`seed=42`) | **Synthetic Longitudinal AR(1) + Shocks** | **`2,000`** unique students x `8` sem = `16,000` rows -> **`14,000`** causal `t->t+1` transitions (`9,793` train / `2,100` cal / `2,107` test across **`301`** unique test students) | Feeds genuine leak-free v3 Hybrid Ensemble (`Stacking-5` / `HAUS`), Conformal 90% PI, and TreeSHAP inference (`0–10` SGPA scale). Evaluated strictly student-disjoint (`0` overlapping `student_id`s). |
| **External Real-World Benchmarks (`OULAD` & `UCI`)** | UCI #349 (`OULAD`) & UCI #320 (`student-mat/por`) | **Real-World Public Empirical** | OULAD: **`28,785`** unique students / `32,593` module enrollments; UCI Math/Por: **`395`** / **`649`** | Independently validates temporal generalization (`OULAD` chronological `2013->2014` `ROC-AUC = 0.8769`, student-disjoint `0.8864`) and small-cohort tabular transfer (`UCI Math R² = 0.8878`). |
| **Legacy Quarantined Files** (`ml_training/data/sample_dataset.csv`, v1 weights) | Pre-existing legacy artifacts | **Synthetic Legacy (Deprecated)** | `200` students / `1,600` rows | Preserved untouched on disk for audit traceability; excluded from all operational predictions and benchmarks. |

### Release Limitations, Scope & Operational Disclosures
- **Synthetic Primary Research Cohort:** Primary V3 forecasting and calibration benchmarks (`SAPFS-Longitudinal-v3`) are synthetic; they establish internal methodological validity and are not live institutional deployment accuracy.
- **Separate External Validation:** Real-world `OULAD` and `UCI` benchmarks are independent external experiments under their respective grading schemas and observation cutoffs, not direct validation of the synthetic operational cohort.
- **Deprecated Legacy V1 Metrics:** Historical V1 metrics (`ml_training/train_models.py`, `backend/ml_models/model_metrics.json`) trained on the uncorrelated Kaggle `student_performance_dataset.csv` are retained strictly for archive reproducibility; `/api/v1/predictions/retrain` returns HTTP `410` Gone.
- **Isolated Demo Accounts Only:** Starter accounts in [`database/seeds/001_seed_data.sql`](database/seeds/001_seed_data.sql) are strictly for isolated local demonstrations and CI smoke tests (`python -m app.db.seed_loader`); never expose seeded demo passwords on public or production instances.
- **Credential Rotation Requirement:** Historically exposed development database credentials in pre-audit Git commits require full rotation (`POSTGRES_PASSWORD` / active DB role password, `SECRET_KEY`, and `JWT_SECRET_KEY`) before any shared or institutional deployment.
- **Container & Remote CI Verification:** Docker Compose static configuration passes locally, while live container builds/runtime checks and the updated GitHub Actions workflow remain unverified until executed on an active Docker host / CI runner.
- **Local Secret-Scanning Scope:** Automated scanners (`gitleaks`, `trufflehog`, `detect-secrets`) were unavailable in the local audit environment; repository hygiene was verified via manual/scripted inspection prior to release staging.

---

## 🔑 Isolated Demo Accounts (`001_seed_data.sql`)

Starter accounts (`Admin`, `Faculty`, and sample `Student` profiles) are defined in [`database/seeds/001_seed_data.sql`](database/seeds/001_seed_data.sql) exclusively for **isolated local demonstrations and automated testing**. Load them only into disposable/local databases via `python -m app.db.seed_loader`, and configure strong environment credentials before deploying anywhere beyond localhost.

---

## 📊 Key Features

- **Calibrated Hybrid Stacking** — 5-model Ridge stacking (XGBoost, LightGBM, CatBoost, Random Forest, masked BiLSTM-Attention) with split conformal intervals
- **Multi-Agent Orchestration** — 8 specialized agents (`31` temporally non-anticipatory features) managing ingestion, Optuna tuning, hybrid ensemble & HAUS gating, forecasting, risk screening, TreeSHAP + Integrated Gradients explainability, recommendations, and advisor chat
- **SHAP Explainability** — Every GPA forecast provides localized feature impact breakdown
- **4-Level Risk Warning System** — Early alerts categorized into Low, Moderate, High, and Critical
- **Trajectory Forecasting** — Future semester trajectory projection across Semesters 1 to 8
- **Role-Based Access** — Tailored portals for Administrators, Faculty Advisors, and Students
- **Real-Time Analytics & PDF Reporting** — Instant dashboards and exportable academic performance evaluations

---

## 🏗️ Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | React 18, Recharts, Tailwind CSS, Zustand, Lucide Icons |
| **Backend** | FastAPI, SQLAlchemy, Pydantic, AsyncPG |
| **Machine Learning** | XGBoost, LightGBM, CatBoost, Scikit-learn, TensorFlow/Keras, SHAP, Optuna |
| **Database** | PostgreSQL 16, Redis |
| **Deployment** | Docker, Nginx, Uvicorn |
| **Authentication** | JWT (RS256/HS256), bcrypt |

---

## 📚 Documentation

| Document | Location |
| :--- | :--- |
| Phase II Complete IEEE Manuscript Evidence | [`research_outputs/FINAL_MANUSCRIPT_EVIDENCE.md`](research_outputs/FINAL_MANUSCRIPT_EVIDENCE.md) |
| Final Reviewer Response Matrix (9/9 Resolved) | [`research_outputs/FINAL_REVIEWER_RESPONSE_MATRIX.md`](research_outputs/FINAL_REVIEWER_RESPONSE_MATRIX.md) |
| Final Phase II Completion & Index Report | [`research_outputs/FINAL_RESEARCH_COMPLETION_REPORT.md`](research_outputs/FINAL_RESEARCH_COMPLETION_REPORT.md) |
| HAUS Novelty & OULAD Validation Reports | [`NOVELTY_VALIDATION_REPORT.md`](research_outputs/NOVELTY_VALIDATION_REPORT.md) · [`EXTERNAL_VALIDATION_REPORT.md`](research_outputs/EXTERNAL_VALIDATION_REPORT.md) |
| SOTA Reproduction, XAI & Fairness Audits | [`COMPETING_METHODS_REPORT.md`](research_outputs/COMPETING_METHODS_REPORT.md) · [`HYBRID_EXPLAINABILITY_REPORT.md`](research_outputs/HYBRID_EXPLAINABILITY_REPORT.md) · [`ROBUSTNESS_AND_FAIRNESS_REPORT.md`](research_outputs/ROBUSTNESS_AND_FAIRNESS_REPORT.md) |
| Reproducibility & Independent Verification | [`INDEPENDENT_METRIC_VERIFICATION.md`](research_outputs/INDEPENDENT_METRIC_VERIFICATION.md) · [`REPRODUCIBILITY_MANIFEST.json`](research_outputs/REPRODUCIBILITY_MANIFEST.json) |
| Verified References (30 Crossref/OpenAlex BibTeX) | [`VERIFIED_REFERENCES.bib`](research_outputs/VERIFIED_REFERENCES.bib) · [`REFERENCE_VERIFICATION.csv`](research_outputs/REFERENCE_VERIFICATION.csv) |
| Final Research Validation Report (Phase I) | [`research_outputs/FINAL_RESEARCH_VALIDATION_REPORT.md`](research_outputs/FINAL_RESEARCH_VALIDATION_REPORT.md) |
| Complete Project & Leakage Audit | [`research_outputs/PROJECT_AUDIT.md`](research_outputs/PROJECT_AUDIT.md) |
| Dataset Provenance & Dataset Card | [`research_outputs/DATASET_PROVENANCE.md`](research_outputs/DATASET_PROVENANCE.md) · [`EXTERNAL_DATASET_CARD.md`](research_outputs/EXTERNAL_DATASET_CARD.md) |
| Software Requirements Specification (SRS) | [`docs/SRS.md`](docs/SRS.md) |
| Technical Documentation (ER, DFD, UML, Architecture) | [`docs/PROJECT_DOCUMENTATION.md`](docs/PROJECT_DOCUMENTATION.md) |
| Interactive API Reference | `http://localhost:8000/api/docs` |

---

*Final Year Project — Smart Academic Performance Forecasting System (SAPFS) — Batch 2021-2025*
