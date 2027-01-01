"""
Cognify AI Learning Platform - Backend API
A modern, AI-powered educational platform with intelligent chat and adaptive learning.

Refactored with clean architecture:
- Core: Configuration, security, utilities
- DB: Database layer with repository pattern
- Models: Domain models
- Schemas: Request/response validation
- Services: Business logic layer
- API: Versioned routes with dependency injection
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
from datetime import datetime
import logging
import os

from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Core imports
from app.core.config import get_settings
from app.analytics import ProductAnalyticsMiddleware

# Database imports
from app.database import Database
from app.db.base import MongoDataStore
from app.db.init_db import InMemoryDataStore

# Service imports
from app.services.ai_service import AIService
from app.pdfReader.extract_pdf import get_ocr_status

# API router
from app.api.v1.router import router as api_v1_router

# Configure structured logging and (optional) Sentry before anything else logs
from app.core.monitoring import setup_logging, init_sentry, request_id_var

_boot_settings = get_settings()
setup_logging(_boot_settings.LOG_LEVEL, _boot_settings.LOG_JSON)
init_sentry(
    _boot_settings.SENTRY_DSN,
    _boot_settings.SENTRY_ENVIRONMENT,
    _boot_settings.SENTRY_TRACES_SAMPLE_RATE,
    _boot_settings.APP_VERSION,
)
logger = logging.getLogger(__name__)

# Suppress bcrypt version warning (known harmless issue with passlib)
logging.getLogger('passlib').setLevel(logging.ERROR)

settings = get_settings()

# ============================================================================
# Application Lifespan
# ============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager - handles startup and shutdown"""
    # Startup
    logger.info("🚀 Cognify AI Learning Platform starting...")
    
    # Connect to MongoDB
    mongodb_connected = await Database.connect_db()
    
    if mongodb_connected:
        logger.info("✅ MongoDB connected")
        app.state.data_store = MongoDataStore(Database.get_db())
    else:
        logger.warning("⚠️  Running without database connection")
        app.state.data_store = InMemoryDataStore()
    
    # Initialize AI service
    app.state.ai_service = AIService()
    
    # Log AI service status
    if app.state.ai_service.active_provider:
        providers = []
        if app.state.ai_service.groq_client:
            providers.append("Groq")
        if app.state.ai_service.gemini_model:
            providers.append("Gemini")
        logger.info(f"✅ AI Service: Enabled ({', '.join(providers)})")
        logger.info(f"✅ Primary Provider: {app.state.ai_service.active_provider.capitalize()}")
    else:
        logger.info("✅ AI Service: Demo Mode")
    
    logger.info("✅ Server ready at http://localhost:8000")
    logger.info("📚 API Docs at http://localhost:8000/docs")
    
    yield
    
    # Shutdown
    logger.info("👋 Cognify AI Learning Platform shutting down...")
    await Database.close_db()

# ============================================================================
# FastAPI Application
# ============================================================================

app = FastAPI(
    title="Cognify AI Learning Platform",
    description="Modern AI-powered educational platform with intelligent chat, adaptive learning, and personalized exams",
    version="3.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
    contact={
        "name": "Cognify Team",
        "url": "https://github.com/Clear20-22/Cognify-AI-Powered-Learning-Platform",
    },
    license_info={
        "name": "MIT",
    }
)
app.add_middleware(ProductAnalyticsMiddleware)

# ============================================================================
# CORS Middleware
# ============================================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers_and_process_time(request, call_next):
    import time, uuid
    request_id = str(uuid.uuid4())
    request_id_var.set(request_id)
    start_time = time.time()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Unhandled error", extra={"method": request.method, "path": request.url.path}
        )
        raise
    process_time = time.time() - start_time
    # Path only (no query string: it can carry user ids); no bodies are ever logged
    logger.info(
        "%s %s -> %s (%.0f ms)", request.method, request.url.path, response.status_code,
        process_time * 1000,
        extra={"request_id": request_id, "method": request.method, "path": request.url.path,
               "status": response.status_code, "duration_ms": round(process_time * 1000)},
    )
    
    # Timing and tracing headers
    response.headers["X-Process-Time"] = f"{process_time:.4f}s"
    response.headers["X-Request-ID"] = request_id
    
    # OWASP Recommended Security Response Headers
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response

# ============================================================================
# Include API Routers
# ============================================================================

# Include all v1 API routes
app.include_router(api_v1_router)

# ============================================================================
# Root Endpoints
# ============================================================================

@app.get("/", tags=["Root"])
async def root():
    """Root endpoint with API information."""
    return {
        "name": "Cognify AI Learning Platform",
        "version": "3.0.0",
        "status": "active",
        "architecture": "Clean Architecture (Refactored)",
        "endpoints": {
            "health": "/health",
            "docs": "/docs",
            "api": "/api"
        },
        "message": "Welcome to Cognify! Check /docs for API documentation."
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint with system status."""
    ai_service = app.state.ai_service
    
    providers = []
    if ai_service.groq_enabled:
        providers.append(f"Groq ({ai_service.groq_model_name})")
    if ai_service.gemini_enabled:
        providers.append(f"Gemini ({ai_service.gemini_model_name})")
    
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "service": "Cognify AI Learning Platform",
        "version": "3.0.0",
        "architecture": "Clean Architecture",
        "ai_service": {
            "available": ai_service.active_provider is not None,
            "primary_provider": ai_service.active_provider or "demo",
            "available_providers": providers if providers else ["demo"],
            "groq_enabled": ai_service.groq_enabled,
            "gemini_enabled": ai_service.gemini_enabled
        },
        "ocr": get_ocr_status(),
        "database": {
            "connected": isinstance(app.state.data_store, MongoDataStore),
            "type": "MongoDB" if isinstance(app.state.data_store, MongoDataStore) else "InMemory"
        },
        "features": {
            "chat": True,
            "exams": True,
            "notes": True,
            "users": True,
            "adaptive_learning": True,
            "content_generation": True
        }
    }

# ============================================================================
# Error Handlers
# ============================================================================

@app.exception_handler(404)
async def not_found_handler(request, exc):
    """Handle 404 errors."""
    return JSONResponse(
        status_code=404,
        content={
            "error": "Not Found",
            "message": "The requested resource was not found",
            "path": str(request.url)
        }
    )


@app.exception_handler(500)
async def internal_error_handler(request, exc):
    """Handle 500 errors."""
    logger.error(f"Internal error: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal Server Error",
            "message": "An unexpected error occurred",
            "detail": str(exc)
        }
    )

# ============================================================================
# Main Entry Point
# ============================================================================

# Masum: live quiz sockets (FR-RT-01..07), outside the /api prefix.
from app.api.v1.live import ws_router as live_ws_router
app.include_router(live_ws_router)

# Masum: publish private updates after successful authorized assignment actions.
from app.api.v1.live import get_live_service
from app.realtime.integration import RealtimeNotificationMiddleware
app.add_middleware(RealtimeNotificationMiddleware, service_factory=get_live_service)


if __name__ == "__main__":
    import uvicorn
    
    port = int(os.getenv("PORT", 8000))
    host = os.getenv("HOST", "0.0.0.0")
    
    uvicorn.run(
        "main:app",
        host=host,
        port=port,
        reload=True,
        log_level="info"
    )
