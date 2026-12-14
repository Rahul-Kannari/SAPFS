# Smart Academic Performance Forecasting System
## Complete Technical Documentation

---

## ER DIAGRAM (Text Representation)

```
USERS ──────┬── STUDENTS ──────┬── ENROLLMENTS ──── COURSES ──┬── DEPARTMENTS
           │                  ├── ACADEMIC_RECORDS            ├── FACULTY
           └── FACULTY ────────┼── ATTENDANCE                  └── ASSIGNMENTS
                              ├── ASSIGNMENT_SUBMISSIONS
                              ├── PREDICTIONS
                              └── PERFORMANCE_TIMESERIES

NOTIFICATIONS ──── USERS
ML_MODELS (standalone metadata table)
```

**Key Relationships:**
- User 1:1 Student (one user per student account)
- User 1:1 Faculty (one user per faculty account)
- Student M:N Courses (via Enrollments)
- Student 1:N Academic Records
- Student 1:N Attendance Records
- Student 1:N Predictions
- Student 1:N Performance Timeseries (used by LSTM)
- Faculty 1:N Courses
- Course 1:N Assignments
- Assignment 1:N Submissions (Student-Assignment junction)
- Department 1:N Students, Faculty, Courses

---

## DFD LEVEL 0 (Context Diagram)

```
                    ┌─────────────────────────────┐
    Admin  ────────►│                             │──────► Reports
    Faculty ───────►│   SAPFS                     │──────► Predictions
    Student ───────►│   (Smart Academic           │──────► Alerts
    External Data──►│   Performance Forecasting   │──────► Analytics
                    │   System)                   │
                    └─────────────────────────────┘
```

---

## DFD LEVEL 1

```
Inputs                  Processes                    Outputs
──────                  ─────────                    ───────
Login Credentials ──► [1.0 Authentication] ──► JWT Token
Student Data ────────► [2.0 Student CRUD] ──► Student Records
Marks/Grades ────────► [3.0 Academic Records] ──► Grade Reports
Attendance ──────────► [4.0 Attendance Mgmt] ──► Attendance Reports
Timeseries Data ─────► [5.0 ML Processing] ──► Predictions
                              │                    Risk Levels
                              ▼                    Recommendations
                        [ML Models DB]
                        XGBoost / LSTM
                        Isolation Forest

Student Records ─────► [6.0 Analytics] ──► Dashboard Stats
                                           Charts & Heatmaps
All Data ────────────► [7.0 Report Gen] ──► PDF Reports
```

---

## DFD LEVEL 2 (ML Subsystem)

```
Raw Student Data
       │
       ▼
[2.1 Data Extraction] ── DB Queries ──► Raw Features
       │
       ▼
[2.2 Preprocessing]
  ├── Missing Value Imputation (Median/Mode)
  ├── Outlier Detection (IQR / Isolation Forest)
  ├── Normalization (StandardScaler)
  └── Sequence Preparation (LSTM window=4)
       │
       ▼
[2.3 Feature Engineering]
  ├── Performance Momentum (SGPA slope)
  ├── Attendance Trend (delta)
  ├── Assignment Completion Rate
  ├── Credit Completion Rate
  └── Backlog Count
       │
       ├──────────────────────────────┐
       ▼                              ▼
[2.4 Tree Base Learners]    [2.5 BiLSTM-Attention]
  Optuna Hypertuning         4-semester sequences (seq_len=4)
  XGB / LGBM / CB / RF       Masking(0.0) + EarlyStopping
  Fold-isolated OOF          MAE ~ 0.475–0.484 (v3/Phase II)
       │                              │
       └──────────┬───────────────────┘
                  ▼
          [2.6 Ensemble/Hybrid]
          Weighted Predictions
                  │
                  ▼
          [2.7 SHAP Analysis]
          Feature Attribution
                  │
                  ▼
          [2.8 Recommendation Engine]
          Personalized Advice
```

---

## UML CLASS DIAGRAM (Key Classes)

```
┌──────────────────┐     ┌──────────────────┐
│     User         │     │    Department    │
├──────────────────┤     ├──────────────────┤
│ id: UUID         │     │ id: UUID         │
│ email: str       │     │ name: str        │
│ hashed_pw: str   │     │ code: str        │
│ role: UserRole   │     │ head_id: UUID    │
│ is_active: bool  │     └──────────────────┘
└────────┬─────────┘              △
         │                        │
    ┌────┴────┐                   │
    │         │                   │
┌───▼──┐  ┌──▼────┐     ┌────────┴─────────┐
│Student│  │Faculty│     │     Course       │
├──────┤  ├───────┤     ├──────────────────┤
│cgpa  │  │desig. │     │course_code: str  │
│risk  │  │spec.  │     │credits: int      │
│sem   │  │dept   │     │semester: int     │
└──┬───┘  └───────┘     └──────────────────┘
   │                              │
   ├── AcademicRecord             ├── Assignment
   ├── Attendance                 └── Enrollment
   ├── Prediction
   └── PerformanceTimeseries

┌──────────────────────────┐
│  PredictionPipeline      │
├──────────────────────────┤
│ xgb_model: XGBRegressor  │
│ lstm_model: Sequential   │
│ scaler: StandardScaler   │
├──────────────────────────┤
│ predict()                │
│ engineer_features()      │
│ generate_shap()          │
│ generate_recommendations()│
└──────────────────────────┘
```

---

## SEQUENCE DIAGRAM: Prediction Flow

```
Frontend      Backend API      ML Pipeline      Database
   │               │                │               │
   │──POST /predict►│                │               │
   │               │──load student──►│               │
   │               │                │──query timeseries►│
   │               │                │◄──ts_data────────│
   │               │◄──student_data─│               │
   │               │──engineer_features►│            │
   │               │                │──XGBoost──────►│
   │               │                │◄──gpa_pred─────│
   │               │                │──SHAP_values───►│
   │               │                │◄──shap──────────│
   │               │                │──recommendations│
   │               │◄──prediction───│               │
   │               │──save prediction►             │
   │               │                │           ◄──save OK
   │◄──result──────│                │               │
```

---

## LITERATURE SURVEY

| # | Paper/Method | Year | Accuracy | Limitations |
|---|-------------|------|----------|-------------|
| 1 | EDM: Decision Trees for grade prediction | 2011 | 71% | No temporal modeling |
| 2 | ANN for student performance | 2014 | 78% | Small dataset |
| 3 | Random Forest + feature selection | 2017 | 83% | No explainability |
| 4 | LSTM for sequential academic data | 2019 | 87% | High data requirement |
| 5 | XGBoost academic prediction | 2020 | 89% | Static features only |
| 6 | Hybrid CNN-LSTM | 2022 | 91% | Complex, not explainable |
| **SAPFS (Phase I/II)** | **XGB+LGBM+CB+RF + BiLSTM-Attn + HAUS** | **2026** | **0.4756 MAE / 0.691 R²** | **90.30% Tol (±1.0 SGPA), OULAD AUC 0.9087** |

---

## RESEARCH GAP

**Identified Gaps in Existing Literature:**
1. Lack of hybrid model combining gradient boosting + sequence modeling
2. No SHAP-based explainability in academic prediction systems
3. Existing systems don't provide actionable personalized recommendations
4. Missing time-series perspective (single-semester snapshots only)
5. No integrated risk classification with 4-tier alert system
6. Absence of real-time dashboard with department-level heatmaps
7. No automated notification system for proactive intervention

**SAPFS Addresses:**
- Hybrid XGBoost + LSTM architecture
- Full SHAP explainability for every prediction
- Personalized recommendation engine (4 categories)
- Multi-semester time-series features
- 4-level risk classification (Low/Medium/High/Critical)
- Real-time interactive dashboard with 30s refresh
- Automated email + in-app notifications

---

## METHODOLOGY

### Phase 1: Data Collection & Preprocessing
1. Extract historical records (min. 2 semesters per student)
2. Handle missing values: median imputation for continuous, mode for categorical
3. Detect and clip outliers using IQR method
4. Normalize features using StandardScaler

### Phase 2: Feature Engineering
1. Performance Momentum: linear slope of last 3 SGPA values
2. Attendance Trend: semester-over-semester delta
3. Assignment Completion Rate: completed/total assignments
4. Credit Completion Rate: earned/attempted credits
5. Average SGPA (last 2 semesters): recency-weighted

### Phase 3: Model Training
1. **Tabular Tree Learners (XGBoost, LightGBM, CatBoost, Random Forest)**: Optuna HPO (3-fold student-disjoint CV), fold-isolated imputation and standardization across 31 temporally non-anticipatory features.
2. **Temporal Sequence Branch (BiLSTM-Attention)**: 4-semester rolling window (`Masking(0.0)`), EarlyStopping + ReduceLROnPlateau.
3. **Ensemble & Uncertainty Meta-Layer**: 4-fold/5-fold student-disjoint Out-of-Fold (OOF) stacking (`Fixed Ridge` & `HAUS-SAPFS Softmax Gating`), Isotonic risk calibration (`SGPA < 6.0`), and Normalized Split Conformal intervals.

### Phase 4: Evaluation
- Primary: MAE, RMSE, R², and Tolerance Accuracy (`±0.50` and `±1.00 SGPA` separately from binary classification accuracy)
- At-Risk Classification (`SGPA < 6.0`): F1-Score, ROC-AUC, PR-AUC, Brier Score, ECE
- Protocols: 5-seed Student-Disjoint Holdout, Chronological (`t<=4 -> t>=6`), Rolling-Origin (`t=4,5,6`), UCI Math (`N=395`), and OULAD (`N=32,593`, Weeks 4/8/12)

### Phase 5: Deployment
- Docker containerization (backend + frontend + db)
- Nginx reverse proxy
- Automated CI/CD pipeline
- Monitoring with health checks

---

## TESTING REPORT

### Automated Test Suites & ML Benchmarks
- `backend/tests/`: Pytest suite covering Auth (`test_auth.py`), Student CRUD (`test_students.py`), Leakage Prevention (`test_leakage.py`), and Predictions (`test_predictions.py`).
- `ml_service/test_models.py`: Leakage-free disjoint verification on independent holdout cohort.
- `verify_research_results.py`: Independent CSV-to-metric recalculation and split-overlap check.

### ML Model Evaluation (5-Seed Student-Disjoint Held-Out Results)
| Metric | Best Solo Tree (v3) | BiLSTM-Attention | Fixed Stacking-5 | HAUS-SAPFS (Phase II) |
|--------|---------------------|------------------|------------------|-----------------------|
| MAE (SGPA) | 0.4794 | 0.4836 | **0.4753** | 0.4756 |
| RMSE (SGPA) | 0.6133 | 0.6184 | **0.6082** | 0.6085 |
| R² Score | 0.6861 | 0.6808 | **0.6913** | 0.6910 |
| Tol (±1.0 SGPA) | 90.11% | 89.84% | **90.43%** | 90.30% |
| At-Risk F1 (`<6.0`) | 0.7224 | 0.7082 | 0.7262 | **0.7276** |
| ROC-AUC | 0.9254 | 0.9219 | **0.9256** | 0.9252 |

---

## USER MANUAL

### Administrator
1. Login: admin@sapfs.edu / Admin@123
2. Navigate to Students → Add Student
3. Go to Predictions → Select Student → Run Prediction
4. View Dashboard for overall statistics
5. Generate Reports from Reports page

### Faculty
1. Login with faculty credentials
2. Go to Attendance → Mark Bulk Attendance for your courses
3. Enter grades via Academic Records module
4. Create assignments with due dates
5. View your department's analytics

### Student
1. Login with student credentials
2. View your performance on Dashboard
3. Check attendance status
4. View AI prediction and recommendations
5. Download your report card

---

## ARCHITECTURE DIAGRAM (Text)

```
┌─────────────────────────────────────────────────────────┐
│                    CLIENT LAYER                          │
│  Browser/Mobile ──► React.js SPA (Port 3000)           │
│  Components: Dashboard, Students, Predictions, Analytics│
└──────────────────────┬──────────────────────────────────┘
                       │ HTTPS/REST API
┌──────────────────────▼──────────────────────────────────┐
│                  API GATEWAY (Nginx)                     │
│             Reverse Proxy, SSL, Rate Limiting           │
└──────────────────────┬──────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│               APPLICATION LAYER (FastAPI)                │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌───────────┐  │
│  │ Auth     │ │ Students │ │Predictions│ │ Dashboard │  │
│  │ Module   │ │ Module   │ │ Module   │ │ Module    │  │
│  └──────────┘ └──────────┘ └────┬─────┘ └───────────┘  │
│                                 │                        │
│  ┌──────────────────────────────▼──────────────────┐    │
│  │           ML Prediction Pipeline                 │    │
│  │  XGBoost ──┐                                     │    │
│  │  LSTM  ────┼──► Ensemble ──► SHAP ──► Reco.      │    │
│  │  IsoForest ┘                                     │    │
│  └──────────────────────────────────────────────────┘    │
└──────────────────────┬──────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────┐
│                   DATA LAYER                             │
│  PostgreSQL 16 ─── Redis Cache ─── File Storage         │
│  15+ tables        Session/Token    ML Models/Uploads   │
└─────────────────────────────────────────────────────────┘
```

---

## DATASET STRATEGY, LINEAGE & ACADEMIC CONSTRAINTS

Due to privacy and availability constraints on proprietary institutional transcripts, SAPFS adopts a **three-tier non-fabricated dataset strategy** without artificially inflating database tables or falsely claiming prospective institutional validation:

1. **Operational Backend Layer (`sapfs_db`: `2,000` Base Paper Records + Seed Starter Accounts):**
   - Populated via `backend/import_csv.py` from `student_performance_dataset.csv` (Public Kaggle CC0, `2,000` unique students, `4.0`-point `Prior_GPA`, cumulative `LMS_Logins 5–299`).
   - Database student count (`~2,000` rows) is an **intentional academic project constraint** kept intact without padding artificial rows.
2. **Backend-to-v3 Feature Compatibility Adapter (`agents.py::prepare_student_orchestrator_inputs`):**
   - Bridges the `4.0`-scale imported records (`final_academic_performance IS NOT NULL`) to the `10.0`-scale `AgentOrchestrator` (`x 2.5`) while strictly preserving `10.0`-point grading defaults for institutional records (`final_academic_performance IS NULL`).
   - Converts term-cumulative `LMS_Logins (5–299)` to weekly login frequency (`lms / 12.0`, domain `[0, 35]`), pulls optional `StudentAcademicFeatures` / `StudentBehavioralFeatures` / `StudentEngagementFeatures` rows from PostgreSQL when present, and applies the persisted training-fold `KNNImputer(k=5)` + `StandardScaler` (`fe_pipeline_v3.pkl`).
3. **Longitudinal Modeling & External Generalization Benchmarks (`ml_service/` & `research_outputs/`):**
   - **In-Domain Benchmark (`SAPFS-Longitudinal-v3`):** `2,000` unique synthetic students x `8` semesters = `16,000` semester rows -> `14,000` causal `t -> t+1` transitions (`2,107` test transitions across `301` unique test students).
   - **Real-World External Validation (`OULAD UCI #349` & `UCI #320`):** Validates predictive behavior on genuine academic datasets (`28,785` OULAD unique students / `32,593` enrollments; `395` UCI Math / `649` UCI Portuguese).
   - **Release Limitations & Verification Boundaries:**
     1. Primary research evaluation relies on synthetic `SAPFS-Longitudinal-v3` trajectories rather than live university exam transcripts.
     2. External `OULAD` and `UCI` results evaluate separate cross-domain experiments under distinct schemas.
     3. Legacy V1 models/metrics (`ml_training/train_models.py`) are deprecated historical artifacts excluded from live forecasting (`POST /api/v1/predictions/retrain` returns HTTP `410`).
     4. Seeded demo accounts (`database/seeds/001_seed_data.sql`) are restricted strictly to isolated local demonstrations.
     5. Historically committed pre-audit credentials must be rotated (`DATABASE_URL` / active PostgreSQL role, `SECRET_KEY`, `JWT_SECRET_KEY`) before non-local deployment.
     6. Live Docker container builds/runtime checks and the updated GitHub Actions CI run remain pending an active Docker host / remote CI trigger.
     7. Dedicated secret-scanning binaries (`gitleaks`, `trufflehog`, `detect-secrets`) were not installed locally during security inspection.
