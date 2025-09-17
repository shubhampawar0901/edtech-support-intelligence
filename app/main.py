from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
import time
import logging
import os

from app.config import settings
from app.core.connections import lifespan_manager
from app.webhook.router import router as webhook_router
from app.api.endpoints import verification_router, health_router

# Import existing route modules
from app.routes import classification, email, reports, dashboard, webhook_status

# Import alert system
from app.api.alert_routes import router as alert_router

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Create FastAPI application with production configuration
docs_url = "/docs" if os.getenv("ENABLE_DOCS", "false").lower() == "true" else None
redoc_url = "/redoc" if os.getenv("ENABLE_DOCS", "false").lower() == "true" else None
openapi_url = "/openapi.json" if os.getenv("ENABLE_DOCS", "false").lower() == "true" else None

app = FastAPI(
    title=settings.API_TITLE,
    description=settings.API_DESCRIPTION,
    version=settings.API_VERSION,
    docs_url=docs_url,
    redoc_url=redoc_url,
    openapi_url=openapi_url,
    lifespan=lifespan_manager  # Handle startup/shutdown connections
)

# Security middleware - production configuration
allowed_hosts = ["*"]
if settings.TRUSTED_HOSTS:
    allowed_hosts = [host.strip() for host in settings.TRUSTED_HOSTS.split(",")]

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=allowed_hosts
)

# CORS middleware - production configuration
cors_origins = ["*"]
if settings.CORS_ALLOWED_ORIGINS:
    cors_origins = [origin.strip() for origin in settings.CORS_ALLOWED_ORIGINS.split(",")]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# Request timing middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    """Add processing time header to all responses"""
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    return response

# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """Global exception handler for unhandled errors"""
    logger.error(f"Unhandled exception: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Internal server error",
            "message": "An unexpected error occurred",
            "path": str(request.url.path)
        }
    )

# Include all routers
# RAG System routers
app.include_router(health_router)
app.include_router(verification_router)
app.include_router(webhook_router)

# Existing application routers
app.include_router(classification.router)
app.include_router(email.router)
app.include_router(reports.router)
app.include_router(dashboard.router)

# Webhook status router
app.include_router(webhook_status.router)

# Alert system router
app.include_router(alert_router)

# Simple health endpoint for basic checks
@app.get("/health", tags=["Health"])
async def simple_health():
    """Simple health check endpoint"""
    return {"ok": True}

