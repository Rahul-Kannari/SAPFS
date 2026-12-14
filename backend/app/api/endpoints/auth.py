from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update, func
from datetime import datetime
from app.db.database import get_db
from app.models.models import User, Student, UserRole
from app.schemas.schemas import Token, LoginRequest, RefreshTokenRequest
from app.core.security import (
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    check_login_rate_limit,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

def _build_student_profile(student: Student, email: str) -> dict:
    return {
        "id": str(student.id),
        "student_id": student.student_id,
        "first_name": student.first_name,
        "last_name": student.last_name,
        "full_name": f"{student.first_name} {student.last_name}",
        "email": email,
        "cgpa": float(student.cgpa) if student.cgpa is not None else None,
        "attendance_pct": float(student.attendance_pct) if student.attendance_pct is not None else None,
        "lms_logins": int(student.lms_logins) if student.lms_logins is not None else None,
        "study_hours": float(student.study_hours) if student.study_hours is not None else None,
        "assignment_submission_rate": float(student.assignment_submission_rate) if student.assignment_submission_rate is not None else None,
        "engagement_score": float(student.engagement_score) if student.engagement_score is not None else None,
        "current_semester": student.current_semester if student.current_semester is not None else 1,
        "risk_level": student.risk_level.value if hasattr(student.risk_level, 'value') else str(student.risk_level),
        "gender": student.gender
    }


@router.post("/login", response_model=Token)
async def login(request: LoginRequest, db: AsyncSession = Depends(get_db), http_request: Request = None):
    client_ip = http_request.client.host if http_request and http_request.client else "unknown"
    check_login_rate_limit(request.email, client_ip)
    # Direct match on email or case-insensitive match
    result = await db.execute(select(User).where(func.lower(User.email) == request.email.lower().strip()))
    user = result.scalar_one_or_none()

    # Fallback: if student entered student_id (e.g. "1") instead of email
    if not user:
        student_res = await db.execute(select(Student).where(Student.student_id == request.email.strip()))
        student_match = student_res.scalar_one_or_none()
        if student_match and student_match.user_id:
            user = (await db.execute(select(User).where(User.id == student_match.user_id))).scalar_one_or_none()
    
    if not user or not verify_password(request.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )
    if not user.is_active:
        raise HTTPException(status_code=400, detail="Account is deactivated")
    
    await db.execute(
        update(User).where(User.id == user.id).values(last_login=datetime.utcnow())
    )
    await db.commit()

    student_profile = None
    if user.role == UserRole.student or str(user.role).lower() == "student":
        student_res = await db.execute(select(Student).where(Student.user_id == user.id))
        student = student_res.scalar_one_or_none()
        if student:
            student_profile = _build_student_profile(student, user.email)
    
    token_data = {"sub": str(user.id), "role": user.role.value if hasattr(user.role, 'value') else str(user.role), "email": user.email}
    return Token(
        access_token=create_access_token(token_data),
        refresh_token=create_refresh_token(token_data),
        token_type="bearer",
        role=user.role,
        user_id=str(user.id),
        student_profile=student_profile
    )

from app.schemas.schemas import Token, LoginRequest, RefreshTokenRequest

@router.post("/refresh", response_model=Token)
async def refresh_token(
    body: RefreshTokenRequest = None,
    refresh_token: str = None,
    db: AsyncSession = Depends(get_db)
):
    token_str = body.refresh_token if body and body.refresh_token else refresh_token
    if not token_str:
        raise HTTPException(status_code=422, detail="Missing refresh token")
    
    payload = decode_token(token_str)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=400, detail="Invalid refresh token")
    
    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    
    token_data = {"sub": str(user.id), "role": user.role.value, "email": user.email}
    return Token(
        access_token=create_access_token(token_data),
        refresh_token=create_refresh_token(token_data),
        token_type="bearer",
        role=user.role,
        user_id=str(user.id)
    )

from app.core.dependencies import get_current_user

@router.get("/me")
async def get_me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    student_profile = None
    if current_user.role == UserRole.student or str(current_user.role).lower() == "student":
        student_res = await db.execute(select(Student).where(Student.user_id == current_user.id))
        student = student_res.scalar_one_or_none()
        if student:
            student_profile = _build_student_profile(student, current_user.email)
    return {
        "id": str(current_user.id),
        "email": current_user.email,
        "role": current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role),
        "is_active": current_user.is_active,
        "is_verified": current_user.is_verified,
        "student_profile": student_profile
    }
