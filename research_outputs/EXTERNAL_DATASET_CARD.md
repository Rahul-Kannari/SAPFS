# External Validation Dataset Card — OULAD (UCI #349) & UCI Student Performance

## 1. Primary Real-World Longitudinal External Benchmark: Open University Learning Analytics Dataset (OULAD)

| Field | Verified Specification |
|---|---|
| **Dataset Name** | Open University Learning Analytics Dataset (OULAD) |
| **UCI ML Repository ID** | **349** (`open+university+learning+analytics+dataset.zip`, `46,748,244` bytes) |
| **License & Citation** | **CC BY 4.0** — Kuzilek, J., Hlosta, M., & Zdrahal, Z. (2017). *Open University Learning Analytics dataset*. Scientific Data, 4, 170171. DOI: `10.1038/sdata.2017.171` |
| **Local Storage Path** | `research_outputs/external_data/oulad/` |
| **Scope** | **32,593** student-module enrollments across **28,785** unique students (`id_student`), **7** STEM/Social Science modules (`AAA`–`GGG`), **4** semester presentations (`2013B`, `2013J`, `2014B`, `2014J`, totaling **22** module-presentations), **206** assessments (`106` TMA, `76` CMA, `24` Exam), and `10.6M` timestamped Virtual Learning Environment (VLE) interaction logs (`studentVle.csv`). |
| **Multi-Enrollment Structure** | **3,808** rows correspond to students enrolled in more than one module/presentation. Naive row-level splitting leaks student identity across train/test; all SAPFS splits use strict **student-disjoint grouping (`id_student`)**. |
| **Target Formulation (No Fake GPAs)** | Binary **Early Academic Risk** (`y_at_risk = 1` for `Fail` [7,052] or `Withdrawn` [10,156] -> **17,208** / 52.80%; `y_at_risk = 0` for `Pass` [12,361] or `Distinction` [3,024] -> **15,385** / 47.20%). Never converted into synthetic 10-point GPA numbers. |
| **Strict Causal Temporal Cutoffs** | Evaluated at **Week 4** (`date <= 28`), **Week 8** (`date <= 56`), and **Week 12** (`date <= 84`). Strips `date_unregistration` completely, masks out any VLE clicks after `cutoff_day`, masks out any assessment where `due_date > cutoff_day` OR `date_submitted > cutoff_day`, and marks missing `?` markers via `na_values=["?"]`. |
| **Validation Protocols** | 1. **Student-Disjoint Holdout** (`GroupShuffleSplit` on `id_student`: 70% train / 15% val / 15% test across Weeks 4, 8, 12).<br>2. **Presentation Chronological Shift** (Train on `2013B`/`2013J` -> Test on unseen students in `2014B`/`2014J` at Week 8). |
| **Demographic Attributes (Fairness Audit)** | `gender` (`M`: 17,875, `F`: 14,718), `disability` (`N`: 29,429, `Y`: 3,164), `age_band` (`0-35`: 22,944, `35-55`: 9,433, `55<=`: 216). Audited post-hoc for equalized odds/F1 equity. |

## 2. Secondary External Benchmark (Phase I Transfer Check): UCI Student Performance (Mathematics)

| Field | Verified Specification |
|---|---|
| **Dataset Name** | UCI Student Performance — Mathematics Track |
| **Source** | Cortez & Silva (2008), Secondary School Portuguese Mathematics (`student-mat.csv`, `N = 395` students, 33 attributes) |
| **Scope & Limitations** | Small single-cohort cross-sectional tabular dataset without multi-semester clickstreams; therefore deep temporal BiLSTM sequences are inapplicable, and only the **tabular Ridge stacking ensemble** (`Random Forest`, `CatBoost`, `LightGBM`, `XGBoost`) was transferred to predict final grade `G3` (`0–20` scale -> Phase I verified holdout `R² = 0.8878`). |
| **Role in Revised Paper** | Demonstrates tabular ensemble transfer on small secondary-school tabular records, while **OULAD (UCI #349)** serves as the definitive large-scale longitudinal temporal + behavioral external benchmark. |
