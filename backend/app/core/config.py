from pydantic_settings import BaseSettings
from pydantic import model_validator
from typing import List, Optional
from urllib.parse import quote_plus
import os
import secrets


def _build_postgres_url(
    driver: str,
    user: str,
    password: str,
    host: str,
    port: int,
    database: str,
) -> str:
    """Construct a SQLAlchemy Postgres URL with percent-encoded user/password."""
    safe_user = quote_plus(user)
    safe_pass = quote_plus(password)
    safe_db = quote_plus(database)
    return f"postgresql+{driver}://{safe_user}:{safe_pass}@{host}:{port}/{safe_db}"


class Settings(BaseSettings):
    # App
    APP_NAME: str = "Smart Academic Performance Forecasting System"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    SECRET_KEY: str = secrets.token_urlsafe(32)

    # Database (direct URLs or component variables supporting special characters)
    DATABASE_URL: str = "postgresql+asyncpg://sapfs_user:sapfs_pass@localhost:5432/sapfs_db"
    DATABASE_SYNC_URL: str = "postgresql://sapfs_user:sapfs_pass@localhost:5432/sapfs_db"
    POSTGRES_HOST: Optional[str] = None
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: Optional[str] = None
    POSTGRES_PASSWORD: Optional[str] = None
    POSTGRES_DB: Optional[str] = None

    # Conservative SQLAlchemy & Uvicorn concurrency defaults suitable for ML inference RAM
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_TIMEOUT: int = 10
    UVICORN_WORKERS: int = 1

    # JWT
    JWT_SECRET_KEY: str = secrets.token_urlsafe(32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # CORS (explicit origins only — wildcard rejected when allow_credentials=True)
    CORS_ORIGINS: List[str] = [
        "http://localhost",
        "http://127.0.0.1",
        "http://localhost:3000",
        "http://localhost:3001",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
        "http://127.0.0.1:5173",
    ]

    @model_validator(mode="after")
    def _assemble_database_urls(self):
        # When component credentials are configured (e.g. Docker Compose) and explicit
        # DATABASE_URL / DATABASE_SYNC_URL are not overridden, encode special chars safely.
        if self.POSTGRES_HOST and self.POSTGRES_USER and self.POSTGRES_PASSWORD is not None and self.POSTGRES_DB:
            if "DATABASE_URL" not in self.model_fields_set and "DATABASE_URL" not in os.environ:
                self.DATABASE_URL = _build_postgres_url(
                    "asyncpg",
                    self.POSTGRES_USER,
                    self.POSTGRES_PASSWORD,
                    self.POSTGRES_HOST,
                    self.POSTGRES_PORT,
                    self.POSTGRES_DB,
                )
            if "DATABASE_SYNC_URL" not in self.model_fields_set and "DATABASE_SYNC_URL" not in os.environ:
                self.DATABASE_SYNC_URL = _build_postgres_url(
                    "psycopg2",
                    self.POSTGRES_USER,
                    self.POSTGRES_PASSWORD,
                    self.POSTGRES_HOST,
                    self.POSTGRES_PORT,
                    self.POSTGRES_DB,
                )
        return self

    # Security Rate Limiting
    RATE_LIMIT_ENABLED: bool = True
    LOGIN_RATE_LIMIT_ATTEMPTS: int = 8
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = 60
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379"
    
    # Email
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@sapfs.edu"
    
    # ML
    ML_MODELS_DIR: str = "./ml_models"
    MODEL_VERSION: str = "v1.0"
    
    # File Upload
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024  # 10MB
    UPLOAD_DIR: str = "./uploads"
    
    # Pagination
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

    class Config:
        env_file = ".env"
        case_sensitive = True

settings = Settings()
