#!/usr/bin/env python3
"""
Script to register Google Drive webhook for file change notifications.
Run this after deploying your webhook endpoint to register it with Google Drive.
"""

import sys
import os
import uuid
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.utils.drive_client import build_drive_client
from app.config import settings

def register_drive_webhook():
    """Register webhook with Google Drive"""
    print("🔧 Registering Google Drive Webhook")
    print("=" * 50)
    
    try:
        # Build Drive client
        drive = build_drive_client()
        print("✅ Google Drive client initialized")
        
        # Get webhook URL from settings
        webhook_url = settings.WEBHOOK_PUBLIC_URL
        if not webhook_url:
            print("❌ WEBHOOK_PUBLIC_URL not set in environment variables!")
            print("   Add this to your .env file:")
            print("   WEBHOOK_PUBLIC_URL=https://your-domain.com/webhook/drive")
            return False
            
        print(f"📡 Webhook URL: {webhook_url}")
        
        # Get start page token
        print("🔍 Getting start page token...")
        start_token_response = drive.changes().getStartPageToken().execute()
        start_page_token = start_token_response['startPageToken']
        print(f"✅ Start page token: {start_page_token}")
        
        # Register webhook
        print("📝 Registering webhook channel...")
        channel_id = str(uuid.uuid4())
        
        request_body = {
            'id': channel_id,
            'type': 'web_hook',
            'address': webhook_url,
            # Optional: Set expiration (max 7 days for changes.watch)
            # 'expiration': str(int(time.time() * 1000) + 6 * 60 * 60 * 1000)  # 6 hours
        }
        
        # Watch for changes
        response = drive.changes().watch(
            pageToken=start_page_token,
            body=request_body
        ).execute()
        
        print("🎉 Webhook registered successfully!")
        print(f"   Channel ID: {response['id']}")
        print(f"   Resource ID: {response['resourceId']}")
        print(f"   Expiration: {response.get('expiration', 'Not set')}")
        
        # Save registration info
        registration_info = {
            'channel_id': response['id'],
            'resource_id': response['resourceId'],
            'expiration': response.get('expiration'),
            'webhook_url': webhook_url,
            'registered_at': datetime.now().isoformat(),
            'start_page_token': start_page_token
        }
        
        print("\n📋 Registration Details:")
        for key, value in registration_info.items():
            print(f"   {key}: {value}")
            
        print("\n✅ Google Drive will now send webhooks to your endpoint!")
        print("🔍 Test by uploading/updating/deleting files in your monitored folder")
        
        return True
        
    except Exception as e:
        print(f"❌ Failed to register webhook: {str(e)}")
        print("\n🔧 Troubleshooting:")
        print("1. Make sure your webhook URL is publicly accessible")
        print("2. Check your Google Drive credentials")
        print("3. Verify DRIVE_FOLDER_ID is set correctly")
        print("4. Ensure your service account has access to the folder")
        return False

def stop_drive_webhook():
    """Stop existing webhook"""
    print("🛑 This would stop the webhook (not implemented)")
    print("   Webhooks automatically expire after ~7 days")
    print("   Or you can stop them via Google Drive API")

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "stop":
        stop_drive_webhook()
    else:
        success = register_drive_webhook()
        if not success:
            sys.exit(1)
