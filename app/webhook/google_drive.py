"""
Google Drive webhook endpoints for handling file change notifications.
"""

import os
import logging
from fastapi import APIRouter, Request
from app.services.rag_pipeline.google_drive.drive_watch import create_drive_watch

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/drive")
async def drive_webhook(request: Request):
    """Handle Google Drive webhook notifications"""
    headers = dict(request.headers)
    body = await request.json() if request.headers.get("content-type") == "application/json" else {}

    logger.info("Drive webhook received")
    logger.info(f"Headers: {headers}")
    logger.info(f"Body: {body}")

    # TODO: call service layer (drive_watch.py) to handle this event
    return {"status": "ok"}


@router.post("/drive/register")
async def register_drive_watch():
    """Register Google Drive watch for file changes"""
    # Get webhook URL from environment variable
    webhook_url = os.getenv("WEBHOOK_PUBLIC_URL")

    if not webhook_url:
        return {"error": "WEBHOOK_PUBLIC_URL not configured in environment"}

    response = create_drive_watch(webhook_url)
    return response