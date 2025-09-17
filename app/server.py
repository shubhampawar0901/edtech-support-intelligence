"""
Production server configuration and ASGI application factory.
This module provides the ASGI application instance for production deployment.
"""

import os
import logging
from typing import Dict, Any

# Configure logging for production
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("/var/log/app/application.log") if os.path.exists("/var/log/app") else logging.NullHandler()
    ]
)

logger = logging.getLogger(__name__)

def create_app() -> "FastAPI":
    """
    Application factory for creating FastAPI instance.
    This is the recommended pattern for production applications.
    """
    from app.main import app
    
    # Production-specific configurations
    configure_production_settings(app)
    
    logger.info("Production FastAPI application created successfully")
    return app

def configure_production_settings(app: "FastAPI") -> None:
    """Configure production-specific settings"""
    
    # Disable docs in production unless explicitly enabled
    if os.getenv("ENABLE_DOCS", "false").lower() != "true":
        app.docs_url = None
        app.redoc_url = None
        app.openapi_url = None
        logger.info("API documentation disabled for production")
    
    # Add production security headers
    @app.middleware("http")
    async def add_security_headers(request, call_next):
        response = await call_next(request)
        
        # Security headers for production
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        
        # HSTS header for HTTPS
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        
        return response
    
    logger.info("Production security headers configured")

def get_app_info() -> Dict[str, Any]:
    """Get application information for monitoring"""
    from app.config import settings
    
    return {
        "name": settings.API_TITLE,
        "version": settings.API_VERSION,
        "environment": "production",
        "schedulers_enabled": os.getenv("ENABLE_SCHEDULERS", "true").lower() == "true",
        "docs_enabled": os.getenv("ENABLE_DOCS", "false").lower() == "true"
    }

# Create the ASGI application instance
app = create_app()

# Export for ASGI servers
application = app

if __name__ == "__main__":
    # This should not be used in production
    # Use: uvicorn app.server:app or gunicorn app.server:app
    logger.warning("Direct execution detected. Use ASGI server for production deployment.")
    print("For production deployment, use:")
    print("uvicorn app.server:app --host 0.0.0.0 --port 8000")
    print("gunicorn app.server:app -w 4 -k uvicorn.workers.UvicornWorker")
