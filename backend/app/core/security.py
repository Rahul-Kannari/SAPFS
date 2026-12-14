from collections import defaultdict, deque
from datetime import datetime, timedelta
import threading
import time
from typing import Deque, Dict, Optional, Union
from jose import JWTError, jwt
from fastapi import HTTPException, status
import bcrypt
from app.core.config import settings

_RATE_LOCK = threading.Lock()
_LOGIN_ATTEMPTS: Dict[str, Deque[float]] = defaultdict(deque)


def check_login_rate_limit(identifier: str, client_ip: str = "unknown") -> None:
    """Sliding-window rate limiter on login attempts per IP and target identifier."""
    if not settings.RATE_LIMIT_ENABLED:
        return
    now = time.monotonic()
    window = settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS
    limit = settings.LOGIN_RATE_LIMIT_ATTEMPTS
    keys = [f"ip:{client_ip}", f"id:{identifier.lower().strip()}"]
    with _RATE_LOCK:
        for k in keys:
            q = _LOGIN_ATTEMPTS[k]
            while q and (now - q[0]) > window:
                q.popleft()
            if len(q) >= limit:
                retry_after = max(1, int(window - (now - q[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many login attempts. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )
        for k in keys:
            _LOGIN_ATTEMPTS[k].append(now)


def reset_rate_limit_store() -> None:
    """Clear in-memory rate limit buckets (intended for isolated test cleanup)."""
    with _RATE_LOCK:
        _LOGIN_ATTEMPTS.clear()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        if isinstance(hashed_password, str):
            hashed_password = hashed_password.encode('utf-8')
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password)
    except Exception:
        return False

def get_password_hash(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire, "type": "access"})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

def create_refresh_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    to_encode.update({"exp": expire, "type": "refresh"})
    return jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)

def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )
