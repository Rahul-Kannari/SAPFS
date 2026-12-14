from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc
from sqlalchemy.orm import selectinload
from uuid import UUID
import csv
import io
from app.db.database import get_db
from app.models.models import Student, Department, Prediction, AcademicRecord, StudentPerformanceTimeseries
from app.core.dependencies import get_current_user, require_faculty_or_admin, ensure_student_access
from app.services.report_service import generate_student_report_card, generate_department_report

router = APIRouter(prefix="/reports", tags=["Reports"])

@router.get("/summary")
async def get_reports_summary(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Get system-wide summary for reports dashboard"""
    from sqlalchemy import func
    from app.models.models import Faculty, Course
    total_students = (await db.execute(select(func.count(Student.id)))).scalar()
    total_faculty  = (await db.execute(select(func.count(Faculty.id)))).scalar()
    total_courses  = (await db.execute(select(func.count(Course.id)))).scalar()
    avg_cgpa = (await db.execute(select(func.avg(Student.cgpa)))).scalar()
    risk_counts = await db.execute(
        select(Student.risk_level, func.count(Student.id)).group_by(Student.risk_level)
    )
    risk_dist = {str(r[0].value if r[0] else 'unknown'): r[1] for r in risk_counts}
    prediction_count = (await db.execute(select(func.count(Prediction.id)))).scalar()
    return {
        "total_students":    total_students,
        "total_faculty":     total_faculty,
        "total_courses":     total_courses,
        "avg_cgpa":          round(float(avg_cgpa or 0), 2),
        "risk_distribution": risk_dist,
        "predictions_made":  prediction_count,
        "report_types": [
            "Student Report Card", "Department Analytics",
            "At-Risk Summary", "Attendance Defaulters",
            "AI Model Metrics", "Student Master CSV"
        ]
    }

@router.get("/student/{student_id}/report-card")
async def download_student_report_card(
    student_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Download PDF report card for a student using verified database records only."""
    student = await ensure_student_access(student_id, current_user, db)

    dept_name = "Unassigned"
    if student.department_id:
        dept_obj = await db.get(Department, student.department_id)
        if dept_obj:
            dept_name = dept_obj.name

    pred_result = await db.execute(
        select(Prediction)
        .where(Prediction.student_id == student_id, Prediction.is_valid == True)
        .order_by(desc(Prediction.prediction_date))
        .limit(1)
    )
    prediction = pred_result.scalar_one_or_none()

    student_data = {
        'first_name': student.first_name,
        'last_name': student.last_name,
        'student_id': student.student_id,
        'department': dept_name,
        'batch_year': student.batch_year,
        'current_semester': student.current_semester,
        'cgpa': float(student.cgpa or 0),
        'risk_level': student.risk_level.value if student.risk_level else 'low',
    }

    pred_data = None
    if prediction:
        pred_data = {
            'predicted_gpa': float(prediction.predicted_gpa or 0),
            'predicted_risk_level': prediction.predicted_risk_level.value if prediction.predicted_risk_level else 'medium',
            'confidence_score': float(prediction.confidence_score or 0),
            'model_version': prediction.model_version or 'v3.0-Stacking',
            'recommendations': prediction.recommendations or {}
        }

    records_res = await db.execute(
        select(AcademicRecord)
        .options(selectinload(AcademicRecord.course))
        .where(AcademicRecord.student_id == student_id)
        .order_by(AcademicRecord.semester_number, AcademicRecord.academic_year)
    )
    records = records_res.scalars().all()

    sem_map: dict = {}
    for r in records:
        sem_no = int(r.semester_number)
        if sem_no not in sem_map:
            sem_map[sem_no] = {
                'semester': sem_no,
                'academic_year': r.academic_year or '',
                'gp_sum': 0.0,
                'credits': 0,
                'courses': [],
            }
        cr = int(r.credits_earned or (r.course.credits if r.course else 4) or 4)
        gp = float(r.grade_points or 0.0)
        sem_map[sem_no]['credits'] += cr
        sem_map[sem_no]['gp_sum'] += gp * cr
        sem_map[sem_no]['courses'].append({
            'course_code': r.course.course_code if r.course else 'N/A',
            'course_name': r.course.name if r.course else 'Course',
            'internal': float(r.internal_marks or 0),
            'external': float(r.external_marks or 0),
            'total': float(r.total_marks or (float(r.internal_marks or 0) + float(r.external_marks or 0))),
            'grade': r.grade or '-',
            'grade_points': gp,
            'credits_earned': cr,
            'passed': bool(r.is_passed),
        })

    if sem_map:
        semesters_out = []
        for sem_no in sorted(sem_map.keys()):
            s_obj = sem_map[sem_no]
            sgpa_calc = round(s_obj['gp_sum'] / max(s_obj['credits'], 1), 2)
            semesters_out.append({
                'semester': sem_no,
                'academic_year': s_obj['academic_year'],
                'sgpa': sgpa_calc,
                'credits': s_obj['credits'],
                'courses': s_obj['courses'],
            })
        transcript = {'semesters': semesters_out}
    else:
        ts_res = await db.execute(
            select(StudentPerformanceTimeseries)
            .where(StudentPerformanceTimeseries.student_id == student_id)
            .order_by(StudentPerformanceTimeseries.semester_number)
        )
        ts_rows = ts_res.scalars().all()
        transcript = {
            'semesters': [
                {
                    'semester': int(t.semester_number),
                    'academic_year': t.academic_year or '',
                    'sgpa': float(t.sgpa or 0),
                    'credits': int(t.credits_earned or 0),
                    'courses': [],
                }
                for t in ts_rows
            ],
            'empty_note': (
                'No course-level academic_records entries recorded yet.'
                if not ts_rows else
                'Showing longitudinal semester summaries (course breakdown pending registrar entry).'
            ),
        }

    pdf_bytes = generate_student_report_card(student_data, transcript, pred_data)

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=report_{student.student_id}.pdf"}
    )


@router.get("/cohort-export")
async def export_cohort_csv(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin),
):
    """Export verified PostgreSQL student roster & risk summaries as CSV."""
    res = await db.execute(
        select(Student, Department.code)
        .outerjoin(Department, Student.department_id == Department.id)
        .order_by(Student.student_id)
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["student_id", "first_name", "last_name", "department", "batch_year", "semester", "cgpa", "attendance_pct", "risk_level"])
    for stu, dcode in res.all():
        writer.writerow([
            stu.student_id,
            stu.first_name,
            stu.last_name,
            dcode or "N/A",
            stu.batch_year,
            stu.current_semester,
            float(stu.cgpa) if stu.cgpa is not None else "",
            float(stu.attendance_pct) if stu.attendance_pct is not None else "",
            stu.risk_level.value if stu.risk_level else "medium",
        ])
    return StreamingResponse(
        io.BytesIO(buf.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sapfs_cohort_roster.csv"},
    )

@router.get("/department/{dept_id}/analytics")
async def download_department_report(
    dept_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin)
):
    """Download PDF department analytics report"""
    dept = await db.get(Department, dept_id)
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    
    result = await db.execute(select(Student).where(Student.department_id == dept_id))
    students = result.scalars().all()
    
    students_data = [
        {'first_name': s.first_name, 'last_name': s.last_name,
         'student_id': s.student_id, 'cgpa': float(s.cgpa or 0),
         'risk_level': s.risk_level.value if s.risk_level else 'low'}
        for s in students
    ]
    
    dept_data = {'name': dept.name, 'code': dept.code}
    pdf_bytes = generate_department_report(dept_data, students_data)
    
    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=dept_{dept.code}_report.pdf"}
    )

@router.get("/risk-summary")
async def get_risk_summary_report(
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin)
):
    """Get JSON summary of all risk levels for report generation"""
    from sqlalchemy import func
    result = await db.execute(
        select(Student.risk_level, func.count(Student.id), func.avg(Student.cgpa))
        .group_by(Student.risk_level)
    )
    rows = result.all()
    return {
        "summary": [{"risk_level": r[0], "count": r[1], "avg_cgpa": round(float(r[2] or 0), 2)} for r in rows],
        "generated_at": "now"
    }
