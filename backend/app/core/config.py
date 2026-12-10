"""
Core Configuration Settings
Centralized configuration using Pydantic Settings
"""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional
import os
from functools import lru_cache


class Settings(BaseSettings):
    """Application settings"""
    
    # App Info
    APP_NAME: str = "Cognify AI Learning Platform"
    APP_VERSION: str = "3.0.0"
    APP_DESCRIPTION: str = "Modern AI-powered educational platform"
    
    # API Settings
    API_V1_PREFIX: str = "/api/v1"
    DEBUG: bool = False
    
    # CORS Settings
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
    ]
    
    # Server Settings
    PORT: int = 8000
    HOST: str = "0.0.0.0"
    
    # Database Settings
    MONGODB_URI: Optional[str] = None
    DATABASE_NAME: str = "cognify_db"
    
    # Authentication
    SECRET_KEY: str = "your-secret-key-change-this-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    REFRESH_COOKIE_NAME: str = "cognify_refresh"
    REFRESH_COOKIE_SECURE: bool = False
    REFRESH_COOKIE_SAMESITE: str = "lax"
    CONSENT_VERSION: str = "2026-12-09"

    # Access Control (RBAC)
    # Comma-separated emails that are granted the admin role on sign-up/sign-in.
    # Admins cannot self-register, so this is how the first admin is created.
    ADMIN_EMAILS: str = ""

    # Login lockout (NFR-SEC-07)
    LOGIN_MAX_FAILED_ATTEMPTS: int = 5
    LOGIN_LOCKOUT_MINUTES: int = 10

    # Per-IP limits for auth endpoints (A3). Many students can share one IP
    # (campus Wi-Fi), so only *failed* sign-ins count, and sign-up is generous.
    AUTH_RATE_LIMIT_WINDOW_MINUTES: int = 10
    SIGNIN_FAILED_PER_IP: int = 30
    SIGNUP_PER_IP: int = 50
    GOOGLE_CLIENT_ID: str = ""

    # Email verification and password reset (A1)
    EMAIL_VERIFICATION_REQUIRED: bool = False
    EMAIL_VERIFICATION_TOKEN_MINUTES: int = 60
    PASSWORD_RESET_TOKEN_MINUTES: int = 30
    FRONTEND_URL: str = "http://localhost:5173"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_TLS: bool = True

    # Teacher sign-up (A4): comma-separated invite codes that make a new account a
    # teacher straight away. Without a valid code an admin must approve the request.
    TEACHER_INVITE_CODES: str = ""
    # Turn off only for local development/demos: then any sign-up may choose teacher.
    TEACHER_SIGNUP_REQUIRES_APPROVAL: bool = True
    # Document uploads: the ONE source of truth for the size limit (backend check,
    # API docs, and the frontend via GET /api/documents/upload-limit)
    DOCUMENT_MAX_UPLOAD_MB: int = 50

    # OCR for scanned PDFs (S6 / W15). Languages are Tesseract codes joined by "+"
    # (eng = English, ben = Bangla); ones that are not installed are skipped.
    OCR_LANGUAGES: str = "eng+ben"
    OCR_DPI: int = 250
    OCR_PAGE_TIMEOUT_SECONDS: int = 60
    OCR_MAX_PAGES: int = 100  # pages OCR-ed per document, to bound processing time

    # Payment provider sandbox credentials (R1).
    BKASH_SANDBOX_USERNAME: Optional[str] = None
    BKASH_SANDBOX_PASSWORD: Optional[SecretStr] = None
    BKASH_SANDBOX_APP_KEY: Optional[SecretStr] = None
    BKASH_SANDBOX_APP_SECRET: Optional[SecretStr] = None
    SSLCOMMERZ_SANDBOX_STORE_ID: Optional[str] = None
    SSLCOMMERZ_SANDBOX_STORE_PASSWORD: Optional[SecretStr] = None
    PAYMENT_CALLBACK_BASE_URL: Optional[str] = None

    # AI Service Settings
    GROQ_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    AI_MODEL_GROQ: str = "openai/gpt-oss-120b"
    AI_MODEL_GEMINI: str = "gemini-3.8-flash"
    AI_MAX_TOKENS: int = 2048
    AI_REQUEST_TIMEOUT_SECONDS: int = 30
    AI_RATE_LIMIT_PER_HOUR: int = 30
    AI_RATE_LIMIT_WINDOW_SECONDS: int = 3600
    # Daily AI request quota per plan (UTC day) - S4 / W13
    AI_DAILY_LIMIT_FREE: int = 20
    AI_DAILY_LIMIT_PRO: int = 200
    # Blended price used for the cost ESTIMATE shown in usage (USD per 1,000 tokens)
    AI_COST_PER_1K_TOKENS_USD: float = 0.001
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_JSON: bool = False  # true = one JSON object per log line (production)

    # Error monitoring (Sentry). Off unless SENTRY_DSN is set.
    SENTRY_DSN: Optional[str] = None
    SENTRY_ENVIRONMENT: str = "development"
    SENTRY_TRACES_SAMPLE_RATE: float = 0.0
    
    class Config:
        env_file = ".env"
        case_sensitive = True
        # Unknown keys in .env (e.g. from older templates) must not crash startup
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()


# Global settings instance
settings = get_settings()
