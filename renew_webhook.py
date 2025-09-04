#!/usr/bin/env python3
"""
Script to renew Google Drive webhook subscription.
Run this when webhooks stop coming in (usually after 24 hours).
"""

import sys
import time
from datetime import datetime, timezone
from app.utils.drive_client import build_drive_client
from app.services.rag_pipeline.google_drive.drive_watch import register_changes_watch, stop_watch
from app.utils.state import load_state, save_state

def check_webhook_status():
    """Check current webhook status"""
    state = load_state()
    channel = state.get("channel", {})
    
    print("🔍 Current Webhook Status:")
    print(f"   Channel ID: {channel.get('id', 'None')}")
    print(f"   Resource ID: {channel.get('resourceId', 'None')}")
    
    expiration = channel.get("expiration")
    if expiration:
        exp_time = datetime.fromtimestamp(expiration / 1000, tz=timezone.utc)
        current_time = datetime.now(timezone.utc)
        
        print(f"   Expiration: {exp_time.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        
        if current_time > exp_time:
            print("   Status: ❌ EXPIRED")
            return False
        else:
            time_left = exp_time - current_time
            print(f"   Status: ✅ Active (expires in {time_left})")
            return True
    else:
        print("   Status: ❌ NO ACTIVE WEBHOOK")
        return False

def renew_webhook():
    """Renew the Google Drive webhook subscription"""
    try:
        print("\n🔄 Renewing Google Drive webhook...")
        
        # Build drive client
        drive = build_drive_client()
        
        # Stop existing webhook if any
        try:
            stop_watch(drive)
            print("✅ Stopped existing webhook")
        except Exception as e:
            print(f"⚠️ Could not stop existing webhook: {e}")
        
        # Register new webhook
        response = register_changes_watch(drive)
        
        print("✅ New webhook registered successfully!")
        print(f"   Channel ID: {response.get('id')}")
        print(f"   Resource ID: {response.get('resourceId')}")
        
        # Show expiration time
        expiration = response.get('expiration')
        if expiration:
            exp_time = datetime.fromtimestamp(int(expiration) / 1000, tz=timezone.utc)
            print(f"   Expires: {exp_time.strftime('%Y-%m-%d %H:%M:%S UTC')}")
        
        return True
        
    except Exception as e:
        print(f"❌ Failed to renew webhook: {e}")
        return False

def main():
    """Main function"""
    print("🚀 Google Drive Webhook Renewal Tool")
    print("=" * 50)
    
    # Check current status
    is_active = check_webhook_status()
    
    if is_active:
        print("\n✅ Webhook is still active. No renewal needed.")
        response = input("\nDo you want to renew anyway? (y/N): ")
        if response.lower() != 'y':
            print("👋 Exiting without changes.")
            return 0
    
    # Renew webhook
    success = renew_webhook()
    
    if success:
        print("\n🎉 Webhook renewal completed!")
        print("📡 Google Drive changes will now be sent to your webhook endpoint.")
        return 0
    else:
        print("\n❌ Webhook renewal failed!")
        return 1

if __name__ == "__main__":
    sys.exit(main())
