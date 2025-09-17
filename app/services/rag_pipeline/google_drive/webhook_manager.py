"""
Google Drive Webhook Manager
Handles automatic webhook validation, renewal, and scheduling.
"""

import logging
import asyncio
from datetime import datetime, timezone, timedelta
from typing import Optional, Dict, Any
from app.utils.drive_client import build_drive_client
from app.services.rag_pipeline.google_drive.drive_watch import register_changes_watch, stop_watch
from app.utils.state import load_state, save_state

logger = logging.getLogger(__name__)


class WebhookManager:
    """Manages Google Drive webhook lifecycle"""
    
    def __init__(self):
        self.drive_client = None
        self._initialized = False
    
    def _get_drive_client(self):
        """Get or create drive client"""
        if self.drive_client is None:
            self.drive_client = build_drive_client()
        return self.drive_client
    
    def is_webhook_valid(self) -> bool:
        """Check if current webhook is valid and not expired"""
        try:
            state = load_state()
            channel = state.get("channel", {})
            
            # Check if webhook exists
            if not channel.get("id") or not channel.get("resourceId"):
                logger.info("No active webhook found")
                return False
            
            # Check expiration
            expiration = channel.get("expiration")
            if not expiration:
                logger.warning("WARNING: Webhook has no expiration time")
                return False
            
            # Convert expiration from milliseconds to datetime
            exp_time = datetime.fromtimestamp(expiration / 1000, tz=timezone.utc)
            current_time = datetime.now(timezone.utc)
            
            # Check if expired or expiring soon (within 1 hour)
            time_until_expiry = exp_time - current_time
            
            if time_until_expiry.total_seconds() <= 0:
                logger.warning(f"ERROR: Webhook expired at {exp_time.strftime('%Y-%m-%d %H:%M:%S UTC')}")
                return False
            elif time_until_expiry.total_seconds() <= 3600:  # 1 hour
                logger.warning(f"WARNING: Webhook expires soon at {exp_time.strftime('%Y-%m-%d %H:%M:%S UTC')}")
                return False
            else:
                logger.info(f"SUCCESS: Webhook valid until {exp_time.strftime('%Y-%m-%d %H:%M:%S UTC')}")
                return True
                
        except Exception as e:
            logger.error(f"ERROR: Error checking webhook validity: {e}")
            return False
    
    def renew_webhook(self) -> bool:
        """Renew the Google Drive webhook subscription"""
        try:
            logger.info("Renewing Google Drive webhook...")
            drive = self._get_drive_client()
            
            # Stop existing webhook if any
            try:
                stop_watch(drive)
                logger.info("SUCCESS: Stopped existing webhook")
            except Exception as e:
                logger.info(f"WARNING: Could not stop existing webhook (may not exist): {e}")
            
            # Register new webhook
            response = register_changes_watch(drive)
            logger.info("SUCCESS: New webhook registered successfully!")
            logger.info(f"Channel ID: {response.get('id')}")
            logger.info(f"Resource ID: {response.get('resourceId')}")
            
            # Log expiration time
            expiration = response.get('expiration')
            if expiration:
                exp_time = datetime.fromtimestamp(int(expiration) / 1000, tz=timezone.utc)
                logger.info(f"Expires: {exp_time.strftime('%Y-%m-%d %H:%M:%S UTC')}")
            
            return True
            
        except Exception as e:
            logger.error(f"ERROR: Failed to renew webhook: {e}")
            return False
    
    def ensure_webhook_active(self) -> bool:
        """Ensure webhook is active, renew if needed"""
        try:
            if self.is_webhook_valid():
                logger.info("SUCCESS: Webhook is already active and valid")
                return True
            
            logger.info("Webhook needs renewal")
            return self.renew_webhook()
            
        except Exception as e:
            logger.error(f"ERROR: Error ensuring webhook is active: {e}")
            return False
    
    async def initialize(self) -> bool:
        """Initialize webhook manager and ensure webhook is active"""
        if self._initialized:
            return True
        
        try:
            logger.info("Initializing Google Drive Webhook Manager...")
            
            # Ensure webhook is active
            success = self.ensure_webhook_active()
            
            if success:
                logger.info("SUCCESS: Google Drive Webhook Manager initialized successfully")
                self._initialized = True
                return True
            else:
                logger.error("ERROR: Failed to initialize webhook manager")
                return False
                
        except Exception as e:
            logger.error(f"ERROR: Error initializing webhook manager: {e}")
            return False
    
    def get_webhook_status(self) -> Dict[str, Any]:
        """Get current webhook status information"""
        try:
            state = load_state()
            channel = state.get("channel", {})
            
            status = {
                "active": False,
                "channel_id": channel.get("id"),
                "resource_id": channel.get("resourceId"),
                "expiration": None,
                "expires_in_seconds": None,
                "status_message": "Unknown"
            }
            
            if not channel.get("id") or not channel.get("resourceId"):
                status["status_message"] = "No active webhook"
                return status
            
            expiration = channel.get("expiration")
            if expiration:
                exp_time = datetime.fromtimestamp(expiration / 1000, tz=timezone.utc)
                current_time = datetime.now(timezone.utc)
                time_until_expiry = exp_time - current_time
                
                status["expiration"] = exp_time.isoformat()
                status["expires_in_seconds"] = int(time_until_expiry.total_seconds())
                
                if time_until_expiry.total_seconds() <= 0:
                    status["status_message"] = "Expired"
                elif time_until_expiry.total_seconds() <= 3600:
                    status["status_message"] = "Expires soon"
                else:
                    status["active"] = True
                    status["status_message"] = "Active"
            
            return status
            
        except Exception as e:
            logger.error(f"Error getting webhook status: {e}")
            return {
                "active": False,
                "status_message": f"Error: {str(e)}"
            }


# Global instance
webhook_manager = WebhookManager()