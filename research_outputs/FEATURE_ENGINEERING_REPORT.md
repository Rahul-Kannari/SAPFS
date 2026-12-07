# Feature Engineering Audit & Specification (Phase 5)

## 1. Feature Count Reconciliation
- **Previous Discrepancy:** Documentation (`README.md`, `research_exporter.py`, `AIAgentsDashboard.jsx`) inconsistently reported **28** or **29** features while `FeatureEngineeringAgent` emitted 29 columns containing an exact duplicate (`backlog_count == backlogs`) and a leaky duplicate (`prev_cgpa == cgpa`).
- **Corrected Canonical Schema:** **31 verified causal features** (`22` base cutoff observables + `9` strictly causal engineered indicators), zero exact duplicates, and zero future/target leakage.

---

## 2. Complete Mathematical Specification of Canonical Features (All Available at Cutoff $t$)

### A. Academic Features (6)
1. `prev_sgpa`: $\text{SGPA}_{i, t-1}$ (`NaN` at $t=1$, imputed via fold-trained `KNNImputer(k=5)`).
2. `prev_cgpa`: $\frac{1}{t-1}\sum_{k=1}^{t-1}\text{SGPA}_{i,k}$ for $t \ge 2$ (`NaN` at $t=1$). Strictly excludes semester $t$.
3. `avg_assignment_score`: Mean continuous assignment score $\in [0, 100]$ at semester $t$.
4. `avg_internal_marks`: Mean internal assessment marks $\in [0, 100]$ at semester $t$.
5. `avg_lab_score`: Mean practical/lab evaluation score $\in [0, 100]$ at semester $t$.
6. `avg_quiz_score`: Mean quiz assessment score $\in [0, 100]$ at semester $t$.

### B. Behavioral Features (5)
7. `lms_login_frequency`: Weekly LMS session count ($\ge 0$).
8. `daily_learning_time_mins`: Average self-study/platform duration per day (minutes).
9. `assignment_submission_delay`: Mean submission delay past deadline (days, $[0, 7]$).
10. `online_course_completion_pct`: Completion ratio of supplementary digital modules ($[0, 100]$).
11. `study_hours_per_week`: Weekly independent study hours ($\ge 0$).

### C. Engagement Features (5)
12. `club_participation`: Number of active technical/academic club roles.
13. `hackathon_count`: Hackathons participated in during semester $t$.
14. `sports_activities`: Extracurricular sports participation count.
15. `workshop_attendance`: Technical workshops attended in semester $t$.
16. `technical_event_count`: Seminars/symposia/competitions attended.

### D. Current-Cutoff Longitudinal Observables (6)
17. `sgpa`: Realized semester $t$ SGPA $\in [0, 10]$.
18. `cgpa`: Cumulative GPA up to and including semester $t$: $\frac{1}{t}\sum_{k=1}^{t}\text{SGPA}_{i,k}$.
19. `attendance_pct`: Semester $t$ attendance percentage $\in [0, 100]$.
20. `assignment_rate`: $\frac{\text{assignments\_completed}_{i,t}}{\max(\text{assignments\_total}_{i,t}, 1)} \in [0, 1]$.
21. `credit_completion_rate`: $\frac{\text{credits\_earned}_{i,t}}{\max(\text{credits\_attempted}_{i,t}, 1)} \in [0, 1]$.
22. `backlogs`: Count of failed courses in semester $t$ ($\ge 0$).

### E. Causal Engineered Indicators (9)
23. `engagement_score`: $0.2\cdot\text{club} + 0.3\cdot\text{hackathon} + 0.1\cdot\text{sports} + 0.2\cdot\text{workshop} + 0.2\cdot\text{tech\_events}$.
24. `learning_intensity`: $0.6\cdot\text{study\_hours\_per\_week} + 0.4\cdot(\text{daily\_learning\_time\_mins}/60)$.
25. `academic_health`: $\text{clip}\big((10\cdot\text{cgpa} - 5\cdot\text{backlogs})/100,\; 0,\; 1\big)$.
26. `digital_engagement`: $0.5\cdot\text{lms\_login\_frequency} + 0.5\cdot(\text{online\_course\_completion\_pct}/100)$.
27. `submission_discipline`: $\frac{1}{1 + \max(0,\;\text{assignment\_submission\_delay})} \in (0, 1]$ (division-by-zero safe).
28. `performance_delta`: $\text{sgpa}_{i,t} - \text{prev\_sgpa}_{i,t}$ ($0.0$ when $t=1$).
29. `sgpa_roll3_mean`: $\frac{1}{|\mathcal{W}_t|}\sum_{k \in \mathcal{W}_t}\text{SGPA}_{i,k}$, where $\mathcal{W}_t = \{\max(1, t-2), \dots, t\}$.
30. `sgpa_volatility`: Sample standard deviation of $\{\text{SGPA}_{i,1}, \dots, \text{SGPA}_{i,t}\}$ ($0.0$ when $t=1$).
31. `attendance_trend`: $\text{attendance\_pct}_{i,t} - \text{attendance\_pct}_{i,t-1}$ ($0.0$ when $t=1$).

See `research_outputs/tables/DATA_DICTIONARY.csv` for observed ranges, means, missing counts, and dtypes.
