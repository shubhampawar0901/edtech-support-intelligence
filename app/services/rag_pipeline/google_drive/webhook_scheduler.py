"""
Google Drive Webhook Scheduler
Handles automatic daily renewal of Google Drive webhooks using APScheduler.
"""

import logging
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from app.services.rag_pipeline.google_drive.webhook_manager import webhook_manager

logger = logging.getLogger(__name__)


class WebhookScheduler:
    """Scheduler for automatic Google Drive webhook renewal"""

    def __init__(self):
        self.scheduler = None
        self._initialized = False

    async def _renew_webhook_job(self):
        """Job function to renew webhook - runs daily at 12:00 AM"""
        try:
            logger.info("Schedule: Daily webhook renewal job started")

            # Check if webhook needs renewal
            if webhook_manager.is_webhook_valid():
                logger.info("SUCCESS: Webhook is still valid, skipping renewal")
                return

            # Renew webhook
            success = webhook_manager.renew_webhook()
            if success:
                logger.info("SUCCESS: Daily webhook renewal completed successfully")
            else:
                logger.error("ERROR: Daily webhook renewal failed")

        except Exception as e:
            logger.error(f"ERROR: Error in daily webhook renewal job: {e}")

    async def _check_webhook_health_job(self):
        """Job function to check webhook health - runs every 6 hours"""
        try:
            logger.info("Checking Webhook health check started")
            status = webhook_manager.get_webhook_status()

            if status["active"]:
                expires_in_hours = status["expires_in_seconds"] / 3600
                logger.info(f"SUCCESS: Webhook is healthy, expires in {expires_in_hours:.1f} hours")
            else:
                logger.warning(f"WARNING: Webhook health issue: {status['status_message']}")

                # Try to renew if not active
                logger.info("Syncing Attempting to renew webhook due to health issue")
                success = webhook_manager.renew_webhook()
                if success:
                    logger.info("SUCCESS: Webhook renewed successfully during health check")
                else:
                    logger.error("ERROR: Failed to renew webhook during health check")

        except Exception as e:
            logger.error(f"ERROR: Error in webhook health check job: {e}")

    def start_scheduler(self):
        """Start the webhook renewal scheduler"""
        try:
            if self.scheduler is not None:
                logger.info("WARNING: Webhook scheduler already running")
                return

            logger.info("Starting Google Drive webhook scheduler...")

            # Create scheduler
            self.scheduler = AsyncIOScheduler()

            # Add daily renewal job at 12:00 AM
            self.scheduler.add_job(
                self._renew_webhook_job,
                trigger=CronTrigger(hour=0, minute=0),  # Daily at 12:00 AM
                id="webhook_daily_renewal",
                name="Google Drive Webhook Daily Renewal",
                replace_existing=True,
                max_instances=1
            )

            # Add health check job every 6 hours
            self.scheduler.add_job(
                self._check_webhook_health_job,
                trigger=CronTrigger(hour="*/6", minute=0),  # Every 6 hours
                id="webhook_health_check",
                name="Google Drive Webhook Health Check",
                replace_existing=True,
                max_instances=1
            )

            # Start scheduler
            self.scheduler.start()
            logger.info("SUCCESS: Google Drive webhook scheduler started successfully")
            logger.info("Schedule: Daily renewal: Every day at 12:00 AM")
            logger.info("Health checks: Every 6 hours")
            self._initialized = True

        except Exception as e:
            logger.error(f"ERROR: Failed to start webhook scheduler: {e}")

    def stop_scheduler(self):
        """Stop the webhook renewal scheduler"""
        try:
            if self.scheduler is not None:
                logger.info("Stopping Google Drive webhook scheduler...")
                self.scheduler.shutdown(wait=False)
                self.scheduler = None
                self._initialized = False
                logger.info("SUCCESS: Webhook scheduler stopped successfully")
            else:
                logger.info("WARNING: Webhook scheduler was not running")
        except Exception as e:
            logger.error(f"ERROR: Error stopping webhook scheduler: {e}")

    def get_scheduler_status(self) -> dict:
        """Get current scheduler status"""
        try:
            if not self.scheduler:
                return {
                    "running": False,
                    "jobs": [],
                    "next_renewal": None,
                    "next_health_check": None
                }

            jobs = []
            next_renewal = None
            next_health_check = None

            for job in self.scheduler.get_jobs():
                job_info = {
                    "id": job.id,
                    "name": job.name,
                    "next_run": job.next_run_time.isoformat() if job.next_run_time else None
                }
                jobs.append(job_info)

                if job.id == "webhook_daily_renewal":
                    next_renewal = job_info["next_run"]
                elif job.id == "webhook_health_check":
                    next_health_check = job_info["next_run"]

            return {
                "running": self.scheduler.running,
                "jobs": jobs,
                "next_renewal": next_renewal,
                "next_health_check": next_health_check
            }

        except Exception as e:
            logger.error(f"Error getting scheduler status: {e}")
            return {
                "running": False,
                "error": str(e)
            }

    def is_initialized(self) -> bool:
        """Check if scheduler is initialized"""
        return self._initialized


# Global instance
webhook_scheduler = WebhookScheduler()