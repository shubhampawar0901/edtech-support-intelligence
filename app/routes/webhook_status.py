"""
Webhook Status API Routes
Provides endpoints to check and manage Google Drive webhook status.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=["webhook"])

@router.get("/status")
async def get_webhook_status() -> Dict[str, Any]:
    """
    Get current Google Drive webhook status.
    
    Returns:
        Dict containing webhook status, expiration, and scheduler info
    """
    try:
        from app.services.rag_pipeline.google_drive.webhook_manager import webhook_manager
        from app.services.rag_pipeline.google_drive.webhook_scheduler import webhook_scheduler
        
        # Get webhook status
        webhook_status = webhook_manager.get_webhook_status()
        
        # Get scheduler status
        scheduler_status = webhook_scheduler.get_scheduler_status()
        
        return {
            "webhook": webhook_status,
            "scheduler": scheduler_status,
            "timestamp": "2025-09-04T19:32:00Z"  # Current timestamp
        }
        
    except Exception as e:
        logger.error(f"Error getting webhook status: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get webhook status: {str(e)}")

@router.post("/renew")
async def renew_webhook() -> Dict[str, Any]:
    """
    Manually renew the Google Drive webhook subscription.
    
    Returns:
        Dict containing renewal result
    """
    try:
        from app.services.rag_pipeline.google_drive.webhook_manager import webhook_manager
        
        logger.info("🔄 Manual webhook renewal requested")
        
        # Renew webhook
        success = webhook_manager.renew_webhook()
        
        if success:
            # Get updated status
            status = webhook_manager.get_webhook_status()
            return {
                "success": True,
                "message": "Webhook renewed successfully",
                "webhook": status
            }
        else:
            return {
                "success": False,
                "message": "Failed to renew webhook",
                "webhook": webhook_manager.get_webhook_status()
            }
            
    except Exception as e:
        logger.error(f"Error renewing webhook: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to renew webhook: {str(e)}")

@router.get("/health")
async def webhook_health_check() -> Dict[str, Any]:
    """
    Perform a health check on the webhook system.
    
    Returns:
        Dict containing health status
    """
    try:
        from app.services.rag_pipeline.google_drive.webhook_manager import webhook_manager
        from app.services.rag_pipeline.google_drive.webhook_scheduler import webhook_scheduler
        
        # Check webhook validity
        is_valid = webhook_manager.is_webhook_valid()
        
        # Get detailed status
        webhook_status = webhook_manager.get_webhook_status()
        scheduler_status = webhook_scheduler.get_scheduler_status()
        
        # Determine overall health
        overall_health = "healthy" if is_valid and scheduler_status.get("running", False) else "unhealthy"
        
        health_info = {
            "overall_health": overall_health,
            "webhook_valid": is_valid,
            "scheduler_running": scheduler_status.get("running", False),
            "details": {
                "webhook": webhook_status,
                "scheduler": scheduler_status
            }
        }
        
        # Add recommendations if unhealthy
        if overall_health == "unhealthy":
            recommendations = []
            if not is_valid:
                recommendations.append("Webhook needs renewal")
            if not scheduler_status.get("running", False):
                recommendations.append("Scheduler is not running")
            health_info["recommendations"] = recommendations
        
        return health_info
        
    except Exception as e:
        logger.error(f"Error in webhook health check: {e}")
        raise HTTPException(status_code=500, detail=f"Health check failed: {str(e)}")

@router.get("/scheduler/status")
async def get_scheduler_status() -> Dict[str, Any]:
    """
    Get detailed scheduler status and job information.
    
    Returns:
        Dict containing scheduler status and job details
    """
    try:
        from app.services.rag_pipeline.google_drive.webhook_scheduler import webhook_scheduler
        
        return webhook_scheduler.get_scheduler_status()
        
    except Exception as e:
        logger.error(f"Error getting scheduler status: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to get scheduler status: {str(e)}")

@router.post("/test")
async def test_webhook_connectivity() -> Dict[str, Any]:
    """
    Test webhook connectivity by checking if we can reach Google Drive API.
    
    Returns:
        Dict containing connectivity test results
    """
    try:
        from app.utils.drive_client import build_drive_client
        
        logger.info("🧪 Testing Google Drive API connectivity")
        
        # Try to build drive client and make a simple API call
        drive = build_drive_client()
        
        # Test API connectivity with a simple call
        about = drive.about().get(fields="user").execute()
        user_email = about.get("user", {}).get("emailAddress", "Unknown")
        
        return {
            "success": True,
            "message": "Google Drive API connectivity successful",
            "details": {
                "service_account_email": user_email,
                "api_accessible": True
            }
        }
        
    except Exception as e:
        logger.error(f"Google Drive API connectivity test failed: {e}")
        return {
            "success": False,
            "message": "Google Drive API connectivity failed",
            "error": str(e)
        }
