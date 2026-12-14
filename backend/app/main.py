from fastapi import FastAPI, HTTPException, Request, Depends, Query, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from datetime import date as date_type, datetime
from uuid import UUID
from typing import Optional
import time
import logging

from app.core.config import settings
from app.core.dependencies import (
    get_current_user,
    require_faculty_or_admin,
    require_admin,
    ensure_student_access,
    get_student_for_user,
    is_student_user,
)
from app.db.database import get_db
from app.api.endpoints import auth, students, predictions, dashboard

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="""
    ## Smart Academic Performance Forecasting System API
    
    A comprehensive academic analytics platform with ML-powered predictions.
    
    ### Features:
    - 🎓 Student & Faculty Management
    - 📊 Academic Records & Attendance Tracking
    - 🤖 XGBoost + LSTM Hybrid Prediction Engine
    - 🔮 GPA & Risk Level Forecasting
    - 💡 SHAP Explainability
    - 📋 Personalized Recommendations
    - 📈 Interactive Dashboard Analytics
    - 📄 Automated Report Generation
    """,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request timing middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response

# Exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    body = {"detail": "Internal server error"}
    if settings.DEBUG:
        body["error"] = str(exc)
    return JSONResponse(status_code=500, content=body)

# Routers
API_PREFIX = "/api/v1"
app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(students.router, prefix=API_PREFIX)
app.include_router(predictions.router, prefix=API_PREFIX)
app.include_router(dashboard.router, prefix=API_PREFIX)

# Additional routers (attendance, faculty, assignments, notifications)
from app.models.models import Faculty, Course, Attendance, Assignment, AssignmentSubmission, Notification, Student, Department
from app.schemas.schemas import (FacultyCreate, FacultyResponse, CourseCreate, CourseResponse,
                                  AttendanceCreate, BulkAttendanceCreate, AttendanceResponse,
                                  AssignmentCreate, AssignmentResponse, SubmissionCreate, SubmissionGrade)

# Faculty Router
faculty_router = APIRouter(prefix="/faculty", tags=["Faculty"])

@faculty_router.get("")
async def list_faculty(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(select(Faculty).options(selectinload(Faculty.department)))
    return result.scalars().all()

@faculty_router.get("/{faculty_id}")
async def get_faculty(faculty_id: UUID, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(
        select(Faculty).options(selectinload(Faculty.department)).where(Faculty.id == faculty_id)
    )
    faculty = result.scalar_one_or_none()
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty member not found")
    return faculty

@faculty_router.post("")
async def create_faculty(data: FacultyCreate, db: AsyncSession = Depends(get_db), current_user = Depends(require_admin)):
    from app.models.models import User
    from app.core.security import get_password_hash
    existing = await db.execute(select(User).where(func.lower(User.email) == data.email.lower().strip()))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Email already registered")
    if data.department_id and not await db.get(Department, data.department_id):
        raise HTTPException(status_code=404, detail="Department not found")
    try:
        user = User(email=data.email, hashed_password=get_password_hash(data.password), role="faculty", is_verified=True)
        db.add(user)
        await db.flush()
        count = (await db.execute(select(func.count(Faculty.id)))).scalar() + 1
        faculty = Faculty(user_id=user.id, faculty_id=f"FAC{str(count).zfill(3)}", **data.model_dump(exclude={'email', 'password'}))
        db.add(faculty)
        await db.commit()
        await db.refresh(faculty)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Faculty record violates unique or reference constraint")
    return faculty

@faculty_router.put("/{faculty_id}")
async def update_faculty(faculty_id: UUID, data: dict, db: AsyncSession = Depends(get_db), current_user = Depends(require_admin)):
    faculty = await db.get(Faculty, faculty_id)
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty member not found")
    allowed = {"first_name", "last_name", "designation", "specialization", "phone", "department_id"}
    for k, v in data.items():
        if k in allowed:
            setattr(faculty, k, v)
    await db.commit()
    await db.refresh(faculty)
    return faculty

app.include_router(faculty_router, prefix=API_PREFIX)

# Courses Router
courses_router = APIRouter(prefix="/courses", tags=["Courses"])

@courses_router.get("")
async def list_courses(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(select(Course))
    return result.scalars().all()

@courses_router.get("/{course_id}")
async def get_course(course_id: UUID, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    course = await db.get(Course, course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return course

@courses_router.post("")
async def create_course(data: CourseCreate, db: AsyncSession = Depends(get_db), current_user = Depends(require_faculty_or_admin)):
    try:
        course = Course(**data.model_dump())
        db.add(course)
        await db.commit()
        await db.refresh(course)
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Course code already exists or invalid reference")
    return course

app.include_router(courses_router, prefix=API_PREFIX)

@app.get(f"{API_PREFIX}/departments")
async def list_departments(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    from app.models.models import Department
    res = await db.execute(select(Department).order_by(Department.code))
    return [{"id": str(d.id), "code": d.code, "name": d.name} for d in res.scalars().all()]

# Attendance Router
attendance_router = APIRouter(prefix="/attendance", tags=["Attendance"])

@attendance_router.get("")
async def list_attendance(
    student_id: Optional[UUID] = None,
    course_id: Optional[UUID] = None,
    date: Optional[date_type] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
):
    query = select(Attendance)
    if is_student_user(current_user):
        own_stu = await get_student_for_user(current_user, db)
        if not own_stu:
            return []
        if student_id and student_id != own_stu.id:
            raise HTTPException(status_code=403, detail="Not authorized to view another student's attendance")
        query = query.where(Attendance.student_id == own_stu.id)
    elif student_id:
        query = query.where(Attendance.student_id == student_id)
    if course_id:
        query = query.where(Attendance.course_id == course_id)
    if date:
        query = query.where(Attendance.date == date)
    result = await db.execute(query.order_by(Attendance.date.desc()).limit(200))
    return result.scalars().all()

@attendance_router.post("/bulk")
async def mark_bulk_attendance(data: BulkAttendanceCreate, db: AsyncSession = Depends(get_db), current_user = Depends(require_faculty_or_admin)):
    course = await db.get(Course, data.course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    fac = (await db.execute(select(Faculty).where(Faculty.user_id == current_user.id))).scalar_one_or_none()
    records_created = 0
    try:
        for record in data.records:
            sid = record.get("student_id")
            if not sid:
                raise HTTPException(status_code=422, detail="Each attendance record requires student_id")
            hr = int(record.get("hour_number", 1))
            existing = (await db.execute(
                select(Attendance).where(
                    Attendance.student_id == sid,
                    Attendance.course_id == data.course_id,
                    Attendance.date == data.date,
                    Attendance.hour_number == hr,
                )
            )).scalar_one_or_none()
            if existing:
                existing.status = record.get("status", "present")
                existing.marked_by = fac.id if fac else existing.marked_by
            else:
                att = Attendance(
                    student_id=sid,
                    course_id=data.course_id,
                    date=data.date,
                    status=record.get("status", "present"),
                    hour_number=hr,
                    marked_by=fac.id if fac else None
                )
                db.add(att)
            records_created += 1
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=409, detail="Duplicate or invalid attendance record in batch")
    from app.core.cache import invalidate_dashboard_cache
    await invalidate_dashboard_cache()
    return {"message": f"Attendance marked for {records_created} students", "count": records_created}

app.include_router(attendance_router, prefix=API_PREFIX)

# Assignments Router
assignments_router = APIRouter(prefix="/assignments", tags=["Assignments"])

@assignments_router.get("")
async def list_assignments(course_id: Optional[UUID] = None, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    query = select(Assignment)
    if course_id:
        query = query.where(Assignment.course_id == course_id)
    result = await db.execute(query)
    return result.scalars().all()

@assignments_router.get("/submissions")
async def list_assignment_submissions(
    assignment_id: Optional[UUID] = None,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
):
    query = select(AssignmentSubmission, Student.first_name, Student.last_name, Student.student_id).join(
        Student, AssignmentSubmission.student_id == Student.id
    )
    if is_student_user(current_user):
        own_stu = await get_student_for_user(current_user, db)
        if not own_stu:
            return []
        query = query.where(AssignmentSubmission.student_id == own_stu.id)
    if assignment_id:
        query = query.where(AssignmentSubmission.assignment_id == assignment_id)
    rows = (await db.execute(query.order_by(AssignmentSubmission.submitted_at.desc()).limit(200))).all()
    return [
        {
            "id": str(sub.id),
            "assignment_id": str(sub.assignment_id),
            "student_id": str(sub.student_id),
            "student_code": scode,
            "student_name": f"{fn} {ln}".strip(),
            "submission_url": sub.submission_url,
            "submitted_at": sub.submitted_at.isoformat() if sub.submitted_at else None,
            "marks_obtained": float(sub.marks_obtained) if sub.marks_obtained is not None else None,
            "status": getattr(sub.status, "value", str(sub.status)),
            "feedback": sub.feedback,
        }
        for sub, fn, ln, scode in rows
    ]

@assignments_router.post("")
async def create_assignment(data: AssignmentCreate, db: AsyncSession = Depends(get_db), current_user = Depends(require_faculty_or_admin)):
    course = await db.get(Course, data.course_id)
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    faculty_result = await db.execute(select(Faculty).where(Faculty.user_id == current_user.id))
    faculty = faculty_result.scalar_one_or_none()
    if not faculty:
        faculty = (await db.execute(select(Faculty).limit(1))).scalar_one_or_none()
    if not faculty and getattr(current_user.role, "value", str(current_user.role)).lower() == "faculty":
        count = (await db.execute(select(func.count(Faculty.id)))).scalar() + 1
        local_part = (current_user.email or "faculty").split("@")[0].replace(".", " ").title().split()
        first_n = local_part[0] if local_part else "Faculty"
        last_n = local_part[-1] if len(local_part) > 1 else "Member"
        faculty = Faculty(
            user_id=current_user.id,
            faculty_id=f"FAC{str(count).zfill(3)}",
            first_name=first_n[:50],
            last_name=last_n[:50],
            designation="Faculty Advisor",
            department_id=course.department_id,
        )
        db.add(faculty)
        await db.flush()
    if not faculty:
        raise HTTPException(status_code=422, detail="At least one faculty profile must exist before creating an assignment")
    assignment = Assignment(**data.model_dump(), faculty_id=faculty.id)
    db.add(assignment)
    await db.commit()
    await db.refresh(assignment)
    return assignment

@assignments_router.post("/submit")
async def submit_assignment(
    data: SubmissionCreate,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user),
):
    await ensure_student_access(data.student_id, current_user, db)
    assignment = await db.get(Assignment, data.assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found")
    existing = (await db.execute(
        select(AssignmentSubmission).where(
            AssignmentSubmission.assignment_id == data.assignment_id,
            AssignmentSubmission.student_id == data.student_id,
        )
    )).scalar_one_or_none()
    if existing:
        existing.submission_url = data.submission_url
        existing.submitted_at = datetime.utcnow()
        existing.status = "submitted"
        await db.commit()
        await db.refresh(existing)
        return existing
    sub = AssignmentSubmission(
        assignment_id=data.assignment_id,
        student_id=data.student_id,
        submission_url=data.submission_url,
        submitted_at=datetime.utcnow(),
        status="submitted",
    )
    db.add(sub)
    await db.commit()
    await db.refresh(sub)
    return sub

@assignments_router.put("/submissions/{submission_id}/grade")
async def grade_submission(
    submission_id: UUID,
    data: SubmissionGrade,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(require_faculty_or_admin),
):
    sub = await db.get(AssignmentSubmission, submission_id)
    if not sub:
        raise HTTPException(status_code=404, detail="Submission not found")
    assignment = await db.get(Assignment, sub.assignment_id)
    if assignment and data.marks_obtained > float(assignment.max_marks or 100):
        raise HTTPException(status_code=422, detail="marks_obtained cannot exceed assignment max_marks")
    fac = (await db.execute(select(Faculty).where(Faculty.user_id == current_user.id))).scalar_one_or_none()
    sub.marks_obtained = data.marks_obtained
    sub.feedback = data.feedback
    sub.status = "graded"
    sub.graded_by = fac.id if fac else None
    sub.graded_at = datetime.utcnow()
    await db.commit()
    await db.refresh(sub)
    return sub

app.include_router(assignments_router, prefix=API_PREFIX)

# Notifications Router
notif_router = APIRouter(prefix="/notifications", tags=["Notifications"])

@notif_router.get("")
async def get_notifications(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    result = await db.execute(
        select(Notification).where(Notification.user_id == current_user.id).order_by(Notification.created_at.desc()).limit(50)
    )
    items = result.scalars().all()
    return [
        {
            "id": str(n.id),
            "user_id": str(n.user_id),
            "title": n.title,
            "message": n.message,
            "notification_type": n.notification_type,
            "is_read": bool(n.is_read),
            "priority": n.priority,
            "metadata": n.notification_metadata,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in items
    ]

@notif_router.put("/read-all")
async def mark_all_read(db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    from sqlalchemy import update
    await db.execute(update(Notification).where(Notification.user_id == current_user.id).values(is_read=True))
    await db.commit()
    return {"message": "All notifications marked as read"}

@notif_router.put("/{notif_id}/read")
async def mark_read(notif_id: UUID, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    notif = await db.get(Notification, notif_id)
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    role_val = getattr(current_user.role, "value", str(current_user.role)).lower()
    if str(notif.user_id) != str(current_user.id) and role_val != "admin":
        raise HTTPException(status_code=403, detail="Not authorized to modify another user's notification")
    notif.is_read = True
    await db.commit()
    return {"message": "Marked as read"}

app.include_router(notif_router, prefix=API_PREFIX)

@app.get("/docs", include_in_schema=False)
async def redirect_docs():
    return RedirectResponse(url="/api/docs")

@app.get("/")
async def root():
    return {"message": f"{settings.APP_NAME} API", "version": settings.APP_VERSION, "docs": "/api/docs"}

@app.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)):
    from app.core.cache import _get_redis
    db_status = "connected"
    redis_status = "unavailable"
    try:
        rc = _get_redis()
        if rc is not None and await rc.ping():
            redis_status = "connected"
    except Exception:
        redis_status = "unavailable"

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unreachable"
        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "database": db_status,
                "redis": redis_status,
                "version": settings.APP_VERSION,
                "timestamp": time.time(),
            },
        )
    return {
        "status": "healthy",
        "database": db_status,
        "redis": redis_status,
        "version": settings.APP_VERSION,
        "timestamp": time.time(),
    }

# Import and register academic records and reports routers
from app.api.endpoints.academic_records import router as academic_records_router
from app.api.endpoints.reports import router as reports_router
from app.api.v2.endpoints.agents import router as agents_v2_router

app.include_router(academic_records_router, prefix=API_PREFIX)
app.include_router(reports_router, prefix=API_PREFIX)
app.include_router(agents_v2_router, prefix="/api/v2")
app.include_router(agents_v2_router, prefix=API_PREFIX)
