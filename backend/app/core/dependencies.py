from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional
from uuid import UUID
from app.db.database import get_db
from app.core.security import decode_token
from app.models.models import User, Student, UserRole

security = HTTPBearer()


def is_student_user(user: User) -> bool:
    role_val = getattr(user.role, "value", str(user.role)).lower()
    return role_val == "student"


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db)
) -> User:
    token = credentials.credentials
    payload = decode_token(token)
    if payload.get("type") not in (None, "access"):
        raise HTTPException(status_code=401, detail="Invalid access token type")
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid token")

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


async def get_student_for_user(current_user: User, db: AsyncSession) -> Optional[Student]:
    res = await db.execute(select(Student).where(Student.user_id == current_user.id))
    return res.scalar_one_or_none()


async def ensure_student_access(
    student_id: UUID,
    current_user: User,
    db: AsyncSession,
) -> Student:
    """Enforce student record ownership: students may only access their own records."""
    student = await db.get(Student, student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if is_student_user(current_user) and str(student.user_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to access another student's records")
    return student


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != UserRole.admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


async def require_faculty_or_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role not in [UserRole.admin, UserRole.faculty]:
        raise HTTPException(status_code=403, detail="Faculty or Admin access required")
    return current_user
