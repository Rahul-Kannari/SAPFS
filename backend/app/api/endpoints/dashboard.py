# pyrefly: ignore [missing-import]
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, case, extract
from app.db.database import get_db
from app.models.models import (
    Student,
    Faculty,
    Course,
    Attendance,
    AcademicRecord,
    Prediction,
    Department,
    StudentPerformanceTimeseries,
)
from app.core.dependencies import get_current_user, is_student_user, get_student_for_user
from app.core.cache import build_scoped_cache_key, cache_get_json, cache_set_json
from datetime import date, timedelta

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats")
async def get_dashboard_stats(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    ckey = build_scoped_cache_key("dash_stats", current_user)
    cached = await cache_get_json(ckey)
    if cached is not None:
        return cached
    if is_student_user(current_user):
        own_stu = await get_student_for_user(current_user, db)
        latest_pred = None
        if own_stu:
            latest_pred = (
                await db.execute(
                    select(Prediction)
                    .where(Prediction.student_id == own_stu.id, Prediction.is_valid == True)
                    .order_by(Prediction.prediction_date.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        stu_is_4pt = bool(
            own_stu
            and own_stu.final_academic_performance is not None
            and own_stu.cgpa is not None
            and float(own_stu.cgpa) <= 4.0
        )
        raw_stu_cgpa = round(float(own_stu.cgpa), 2) if own_stu and own_stu.cgpa is not None else None
        pred_gpa_val = float(latest_pred.predicted_gpa) if latest_pred and latest_pred.predicted_gpa is not None else None
        payload = {
            "scope": "student",
            "total_students": 1 if own_stu else 0,
            "avg_cgpa": raw_stu_cgpa,
            "cgpa_scale": "4.0" if stu_is_4pt else "10.0",
            "avg_cgpa_10pt": round(raw_stu_cgpa * 2.5, 2) if (raw_stu_cgpa is not None and stu_is_4pt) else raw_stu_cgpa,
            "avg_attendance": round(float(own_stu.attendance_pct), 2) if own_stu and own_stu.attendance_pct is not None else None,
            "risk_level": own_stu.risk_level.value if own_stu and own_stu.risk_level else None,
            "study_hours": float(own_stu.study_hours) if own_stu and own_stu.study_hours is not None else None,
            "assignment_submission_rate": float(own_stu.assignment_submission_rate) if own_stu and own_stu.assignment_submission_rate is not None else None,
            "lms_logins": own_stu.lms_logins if own_stu else None,
            "engagement_score": float(own_stu.engagement_score) if own_stu and own_stu.engagement_score is not None else None,
            "latest_predicted_gpa": pred_gpa_val,
            "latest_predicted_gpa_4pt": round(pred_gpa_val / 2.5, 2) if (pred_gpa_val is not None and stu_is_4pt) else None,
        }
        await cache_set_json(ckey, payload, ttl_seconds=60)
        return payload

    total_students = (await db.execute(select(func.count(Student.id)))).scalar() or 0
    total_faculty = (await db.execute(select(func.count(Faculty.id)))).scalar() or 0
    total_courses = (await db.execute(select(func.count(Course.id)))).scalar() or 0
    avg_cgpa = (await db.execute(select(func.avg(Student.cgpa)))).scalar()
    high_risk = (await db.execute(
        select(func.count(Student.id)).where(Student.risk_level.in_(["high", "critical"]))
    )).scalar() or 0
    predictions_made = (await db.execute(select(func.count(Prediction.id)))).scalar() or 0

    pass_agg = (await db.execute(
        select(
            func.count(AcademicRecord.id).label("total"),
            func.sum(case((AcademicRecord.is_passed == True, 1), else_=0)).label("passed"),
        )
    )).first()
    if pass_agg and pass_agg.total:
        pass_rate = round(((pass_agg.passed or 0) / pass_agg.total) * 100, 1)
    else:
        # Scale-aware passing rate (>= 4.0 on 10-pt scale, i.e., >= 1.6 on 4.0-pt scale)
        ts_max_subq = (
            select(
                StudentPerformanceTimeseries.student_id.label("sid"),
                func.max(StudentPerformanceTimeseries.sgpa).label("max_sgpa"),
            )
            .group_by(StudentPerformanceTimeseries.student_id)
            .subquery()
        )
        passing_stu = (
            await db.execute(
                select(func.count(Student.id))
                .outerjoin(ts_max_subq, Student.id == ts_max_subq.c.sid)
                .where(
                    case(
                        ((Student.cgpa <= 4.0) & (func.coalesce(ts_max_subq.c.max_sgpa, 4.0) <= 4.0), Student.cgpa >= 1.6),
                        else_=Student.cgpa >= 4.0,
                    )
                )
            )
        ).scalar() or 0
        pass_rate = round((passing_stu / total_students) * 100, 1) if total_students else None

    thirty_days_ago = date.today() - timedelta(days=30)
    attendance_data = await db.execute(
        select(
            func.count(Attendance.id).label("total"),
            func.sum(case((Attendance.status == "present", 1), else_=0)).label("present")
        ).where(Attendance.date >= thirty_days_ago)
    )
    att_row = attendance_data.first()
    if att_row and att_row.total and att_row.total > 0:
        avg_att = round(((att_row.present or 0) / att_row.total) * 100, 2)
    else:
        stu_att = (await db.execute(select(func.avg(Student.attendance_pct)))).scalar()
        avg_att = round(float(stu_att or 0), 2) if stu_att is not None else None

    # Real recent high/critical risk alerts from PostgreSQL
    risk_rows = (
        await db.execute(
            select(Student)
            .where(Student.risk_level.in_(["medium", "high", "critical"]))
            .order_by(Student.cgpa.asc().nullslast())
            .limit(5)
        )
    ).scalars().all()
    recent_alerts = [
        {
            "student_id": str(st.id),
            "name": f"{st.first_name} {st.last_name}",
            "risk": st.risk_level.value if st.risk_level else "medium",
            "issue": f"CGPA {float(st.cgpa):.2f} • Attendance {float(st.attendance_pct or 0):.1f}%",
        }
        for st in risk_rows
    ]

    # Real Top (>=7.5 on 10-pt normalized scale) vs At-Risk (high/critical) radar comparison
    norm_cgpa_expr = case(
        ((Student.final_academic_performance.is_not(None)) & (Student.cgpa <= 4.0), Student.cgpa * 2.5),
        else_=Student.cgpa,
    )
    four_pt_cnt = (
        await db.execute(
            select(func.count(Student.id)).where(
                Student.final_academic_performance.is_not(None), Student.cgpa <= 4.0
            )
        )
    ).scalar() or 0
    avg_cgpa_10pt = (await db.execute(select(func.avg(norm_cgpa_expr)))).scalar()
    dominant_scale = "4.0" if (total_students and (four_pt_cnt / total_students) >= 0.5) else "10.0"

    top_agg = (
        await db.execute(
            select(
                func.avg(Student.attendance_pct),
                func.avg(Student.assignment_submission_rate),
                func.avg(norm_cgpa_expr),
                func.avg(Student.study_hours),
                func.avg(Student.engagement_score),
            ).where(norm_cgpa_expr >= 7.5)
        )
    ).first()
    risk_agg = (
        await db.execute(
            select(
                func.avg(Student.attendance_pct),
                func.avg(Student.assignment_submission_rate),
                func.avg(norm_cgpa_expr),
                func.avg(Student.study_hours),
                func.avg(Student.engagement_score),
            ).where(Student.risk_level.in_(["high", "critical"]))
        )
    ).first()
    skill_radar = [
        {"subject": "Attendance", "A": round(float(top_agg[0] or 0), 1), "B": round(float(risk_agg[0] or 0), 1), "fullMark": 100},
        {"subject": "Assignments", "A": round(float(top_agg[1] or 0), 1), "B": round(float(risk_agg[1] or 0), 1), "fullMark": 100},
        {"subject": "CGPA (0-100)", "A": round(float(top_agg[2] or 0) * 10, 1), "B": round(float(risk_agg[2] or 0) * 10, 1), "fullMark": 100},
        {"subject": "Study Index", "A": round(min(100.0, float(top_agg[3] or 0) * 2.5), 1), "B": round(min(100.0, float(risk_agg[3] or 0) * 2.5), 1), "fullMark": 100},
        {"subject": "Engagement", "A": round(float(top_agg[4] or 0), 1), "B": round(float(risk_agg[4] or 0), 1), "fullMark": 100},
    ] if total_students else []

    payload = {
        "scope": "institution",
        "total_students": total_students,
        "total_faculty": total_faculty,
        "total_courses": total_courses,
        "avg_cgpa": round(float(avg_cgpa), 2) if avg_cgpa is not None else None,
        "cgpa_scale": dominant_scale,
        "avg_cgpa_10pt": round(float(avg_cgpa_10pt), 2) if avg_cgpa_10pt is not None else None,
        "high_risk_students": high_risk,
        "avg_attendance": avg_att,
        "predictions_made": predictions_made,
        "pass_rate": pass_rate,
        "recent_alerts": recent_alerts,
        "skill_radar": skill_radar,
    }
    await cache_set_json(ckey, payload, ttl_seconds=60)
    return payload


@router.get("/performance-trends")
async def get_performance_trends(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    ckey = build_scoped_cache_key("perf_trends", current_user)
    cached = await cache_get_json(ckey)
    if cached is not None:
        return cached
    query = select(
        StudentPerformanceTimeseries.semester_number,
        func.avg(StudentPerformanceTimeseries.sgpa).label("avg_sgpa"),
        func.avg(StudentPerformanceTimeseries.attendance_percentage).label("avg_attendance"),
        func.avg(StudentPerformanceTimeseries.backlogs).label("avg_backlogs"),
    )
    if is_student_user(current_user):
        own_stu = await get_student_for_user(current_user, db)
        if not own_stu:
            return []
        query = query.where(StudentPerformanceTimeseries.student_id == own_stu.id)

    result = await db.execute(
        query.group_by(StudentPerformanceTimeseries.semester_number)
        .order_by(StudentPerformanceTimeseries.semester_number)
    )
    rows = result.all()
    payload = [
        {
            "semester": r.semester_number,
            "avg_sgpa": round(float(r.avg_sgpa or 0), 2),
            "avg_attendance": round(float(r.avg_attendance or 0), 2),
            "avg_backlogs": round(float(r.avg_backlogs or 0), 2)
        }
        for r in rows
    ]
    await cache_set_json(ckey, payload, ttl_seconds=60)
    return payload


@router.get("/risk-heatmap")
async def get_risk_heatmap(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    ckey = build_scoped_cache_key("risk_heatmap", current_user)
    cached = await cache_get_json(ckey)
    if cached is not None:
        return cached
    query = select(
        Department.name,
        Student.risk_level,
        func.count(Student.id).label("count")
    ).join(Department, Student.department_id == Department.id)
    if is_student_user(current_user):
        own_stu = await get_student_for_user(current_user, db)
        if not own_stu:
            return {}
        query = query.where(Student.id == own_stu.id)

    result = await db.execute(query.group_by(Department.name, Student.risk_level))
    rows = result.all()

    heatmap = {}
    for r in rows:
        key = r.risk_level.value if hasattr(r.risk_level, "value") else str(r.risk_level)
        if r.name not in heatmap:
            heatmap[r.name] = {"low": 0, "medium": 0, "high": 0, "critical": 0}
        heatmap[r.name][key] = r.count

    await cache_set_json(ckey, heatmap, ttl_seconds=60)
    return heatmap


@router.get("/attendance-analytics")
async def get_attendance_analytics(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    ckey = build_scoped_cache_key("att_analytics", current_user)
    cached = await cache_get_json(ckey)
    if cached is not None:
        return cached
    query = select(
        extract('month', Attendance.date).label("month"),
        func.count(Attendance.id).label("total"),
        func.sum(case((Attendance.status == "present", 1), else_=0)).label("present")
    )
    if is_student_user(current_user):
        own_stu = await get_student_for_user(current_user, db)
        if not own_stu:
            return []
        query = query.where(Attendance.student_id == own_stu.id)

    result = await db.execute(
        query.group_by(extract('month', Attendance.date))
        .order_by(extract('month', Attendance.date))
    )
    rows = result.all()
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    payload = [
        {
            "month": months[int(r.month) - 1],
            "total": r.total,
            "present": r.present or 0,
            "percentage": round(((r.present or 0) / (r.total or 1)) * 100, 2)
        }
        for r in rows
    ]
    await cache_set_json(ckey, payload, ttl_seconds=60)
    return payload


@router.get("/analytics-summary")
async def get_analytics_summary(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
):
    """Real DB analytics summary replacing frontend Math.random() & hardcoded AnalyticsPage arrays."""
    ckey = build_scoped_cache_key("analytics_summary", current_user)
    cached = await cache_get_json(ckey)
    if cached is not None:
        return cached
    own_stu = None
    if is_student_user(current_user):
        own_stu = await get_student_for_user(current_user, db)
        if not own_stu:
            return {"semester_bands": [], "gpa_distribution": [], "correlation_points": [], "subject_stats": []}

    # 1. Semester bands from real StudentPerformanceTimeseries
    ts_q = select(
        StudentPerformanceTimeseries.semester_number,
        func.avg(StudentPerformanceTimeseries.sgpa).label("avg_gpa"),
        func.max(StudentPerformanceTimeseries.sgpa).label("top_gpa"),
        func.min(StudentPerformanceTimeseries.sgpa).label("bottom_gpa"),
        func.avg(StudentPerformanceTimeseries.attendance_percentage).label("avg_att"),
    )
    if own_stu:
        ts_q = ts_q.where(StudentPerformanceTimeseries.student_id == own_stu.id)
    ts_rows = (
        await db.execute(ts_q.group_by(StudentPerformanceTimeseries.semester_number).order_by(StudentPerformanceTimeseries.semester_number))
    ).all()
    semester_bands = [
        {
            "sem": f"S{r.semester_number}",
            "avgGPA": round(float(r.avg_gpa or 0), 2),
            "topGPA": round(float(r.top_gpa or 0), 2),
            "bottomGPA": round(float(r.bottom_gpa or 0), 2),
            "avgAttendance": round(float(r.avg_att or 0), 1),
        }
        for r in ts_rows
    ]

    # 2. GPA distribution buckets from real Student rows (normalized to 10-pt equivalence for cross-scale consistency)
    norm_stu_cgpa = case(
        ((Student.final_academic_performance.is_not(None)) & (Student.cgpa <= 4.0), Student.cgpa * 2.5),
        else_=Student.cgpa,
    )
    stu_q = select(norm_stu_cgpa, Student.attendance_pct, Student.study_hours).where(Student.cgpa.is_not(None))
    if own_stu:
        stu_q = stu_q.where(Student.id == own_stu.id)
    stu_rows = (await db.execute(stu_q.limit(2500))).all()

    buckets = [
        ("0.0-4.0", 0.0, 4.0, "#7c3aed"),
        ("4.0-5.0", 4.0, 5.0, "#ef4444"),
        ("5.0-6.0", 5.0, 6.0, "#f97316"),
        ("6.0-7.0", 6.0, 7.0, "#f59e0b"),
        ("7.0-8.0", 7.0, 8.0, "#10b981"),
        ("8.0-9.0", 8.0, 9.0, "#3b82f6"),
        ("9.0-10.0", 9.0, 10.01, "#8b5cf6"),
    ]
    gpa_distribution = []
    for label, lo, hi, color in buckets:
        cnt = sum(1 for r in stu_rows if lo <= float(r[0]) < hi)
        gpa_distribution.append({"range": label, "count": cnt, "color": color})

    # 3. Real correlation scatter points & Pearson r (attendance vs cgpa, anonymized)
    corr_raw = [(float(r[1]), float(r[0]), float(r[2] or 0)) for r in stu_rows if r[1] is not None]
    correlation_points = [
        {"attendance": round(a, 1), "gpa": round(g, 2), "study_hours": round(sh, 1)}
        for a, g, sh in corr_raw
    ][:200]
    pearson_r = None
    if len(corr_raw) >= 3:
        xs = [p[0] for p in corr_raw]
        ys = [p[1] for p in corr_raw]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
        pearson_r = round(num / den, 3) if den > 1e-9 else None

    # 4. Attendance distribution summary + below-75% students (role-scoped)
    below_75_cnt = sum(1 for a, _, _ in corr_raw if a < 75.0)
    below_60_cnt = sum(1 for a, _, _ in corr_raw if a < 60.0)
    high_90_cnt = sum(1 for a, _, _ in corr_raw if a >= 90.0)
    overall_att = round(sum(a for a, _, _ in corr_raw) / len(corr_raw), 1) if corr_raw else None
    attendance_summary = {
        "overall_attendance": overall_att,
        "below_75": below_75_cnt,
        "below_60": below_60_cnt,
        "high_90_plus": high_90_cnt,
    }
    low_att_q = (
        select(Student.first_name, Student.last_name, Department.code, Student.attendance_pct)
        .outerjoin(Department, Student.department_id == Department.id)
        .where(Student.attendance_pct.is_not(None), Student.attendance_pct < 75.0)
        .order_by(Student.attendance_pct.asc())
        .limit(20)
    )
    if own_stu:
        low_att_q = low_att_q.where(Student.id == own_stu.id)
    low_att_rows = (await db.execute(low_att_q)).all()
    low_attendance_students = [
        {
            "name": f"{fn} {ln}".strip(),
            "dept": dcode or "N/A",
            "att": round(float(att_v), 1),
        }
        for fn, ln, dcode, att_v in low_att_rows
    ]

    # 5. Subject / Course averages from AcademicRecord joined Course
    rec_q = (
        select(
            Course.name,
            func.avg(AcademicRecord.total_marks).label("avg_marks"),
            func.count(AcademicRecord.id).label("total"),
            func.sum(case((AcademicRecord.is_passed == True, 1), else_=0)).label("passed"),
        )
        .join(Course, AcademicRecord.course_id == Course.id)
    )
    if own_stu:
        rec_q = rec_q.where(AcademicRecord.student_id == own_stu.id)
    rec_rows = (await db.execute(rec_q.group_by(Course.name).limit(12))).all()
    palette = ["#3b82f6", "#8b5cf6", "#ef4444", "#10b981", "#f59e0b", "#06b6d4"]
    subject_stats = [
        {
            "subject": r.name,
            "avg": round(float(r.avg_marks or 0), 1),
            "pass": round(((r.passed or 0) / max(r.total or 1, 1)) * 100, 1),
            "color": palette[i % len(palette)],
        }
        for i, r in enumerate(rec_rows)
    ]

    payload = {
        "semester_bands": semester_bands,
        "gpa_distribution": gpa_distribution,
        "correlation_points": correlation_points,
        "pearson_r": pearson_r,
        "attendance_summary": attendance_summary,
        "low_attendance_students": low_attendance_students,
        "subject_stats": subject_stats,
    }
    await cache_set_json(ckey, payload, ttl_seconds=60)
    return payload
