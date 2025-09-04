#!/usr/bin/env python3
"""
Simple script to trigger manual sync by calling the webhook endpoint directly.
This simulates Google Drive sending webhook events for existing files.
"""

import asyncio
import sys
import requests
import json
from sqlalchemy import create_engine, text
from app.config.settings import Settings

settings = Settings()

def get_active_documents():
    """Get all active documents from database"""
    try:
        engine = create_engine(settings.DATABASE_URL)
        
        with engine.connect() as conn:
            result = conn.execute(text("""
                SELECT google_drive_id, google_drive_name, mime_type
                FROM documents 
                WHERE is_active = 1 AND sync_status = 'synced'
                ORDER BY created_at DESC
            """))
            
            return result.fetchall()
    except Exception as e:
        print(f"❌ Failed to get documents: {e}")
        return []

def trigger_webhook_for_document(doc):
    """Trigger webhook for a specific document"""
    try:
        # Webhook payload (simulating Google Drive webhook)
        webhook_data = {
            "kind": "api#channel",
            "id": "manual-trigger",
            "resourceId": "manual",
            "resourceUri": "manual-sync",
            "expiration": "9999999999999"
        }
        
        # Headers (simulating Google Drive webhook headers)
        headers = {
            "Content-Type": "application/json",
            "X-Goog-Channel-ID": "manual-trigger",
            "X-Goog-Channel-Token": "manual-sync",
            "X-Goog-Resource-ID": "manual",
            "X-Goog-Resource-State": "change",
            "X-Goog-Message-Number": "1"
        }
        
        print(f"🔄 Triggering webhook for: {doc.google_drive_name}")
        print(f"   Google Drive ID: {doc.google_drive_id}")
        
        # Call the webhook endpoint
        response = requests.post(
            "http://localhost:5000/webhook/drive",
            json=webhook_data,
            headers=headers,
            timeout=30
        )
        
        if response.status_code == 200:
            print(f"   ✅ Webhook triggered successfully")
            return True
        else:
            print(f"   ❌ Webhook failed: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        print(f"   ❌ Error triggering webhook: {e}")
        return False

async def main():
    """Main function"""
    print("🚀 MANUAL WEBHOOK TRIGGER TOOL")
    print("=" * 50)
    
    # Get active documents
    print("📄 Getting active documents...")
    documents = get_active_documents()
    
    if not documents:
        print("⚠️ No active documents found")
        return 0
    
    print(f"📋 Found {len(documents)} active documents:")
    for i, doc in enumerate(documents, 1):
        print(f"   {i}. {doc.google_drive_name}")
    
    # Confirm action
    print(f"\nThis will trigger webhook processing for all {len(documents)} documents.")
    response = input("Continue? (y/N): ")
    if response.lower() != 'y':
        print("👋 Operation cancelled.")
        return 0
    
    # Trigger webhooks
    print("\n🔄 Triggering webhooks...")
    success_count = 0
    
    for doc in documents:
        if trigger_webhook_for_document(doc):
            success_count += 1
        
        # Small delay between requests
        await asyncio.sleep(2)
    
    print(f"\n📊 SUMMARY:")
    print(f"   ✅ Successful: {success_count}")
    print(f"   ❌ Failed: {len(documents) - success_count}")
    print(f"   📄 Total: {len(documents)}")
    
    if success_count > 0:
        print(f"\n⏳ Wait a few moments for processing to complete...")
        print(f"📊 Then run: python simple_chunk_check.py")
        return 0
    else:
        print(f"\n❌ No webhooks were triggered successfully")
        return 1

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
