#!/usr/bin/env python3
"""
Script to re-sync all active documents to vector store.
This fixes the mismatch between database chunks and vector store.
"""

import asyncio
import sys
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from app.config.settings import Settings
from app.db.models.documents import Document
from app.services.rag_pipeline.document_sync_service import DocumentSyncService

settings = Settings()

async def resync_all_documents():
    """Re-sync all active documents to vector store"""
    print("🔄 RE-SYNCING ALL DOCUMENTS TO VECTOR STORE")
    print("=" * 60)
    
    try:
        # Create database session
        engine = create_engine(settings.DATABASE_URL)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        
        # Initialize document sync service
        sync_service = DocumentSyncService()
        
        # Get all active documents
        active_docs = db.query(Document).filter(Document.is_active == 1).all()
        
        if not active_docs:
            print("⚠️ No active documents found to re-sync")
            return True
        
        print(f"📄 Found {len(active_docs)} active documents to re-sync")
        
        success_count = 0
        error_count = 0
        
        for doc in active_docs:
            print(f"\n🔄 Re-syncing: {doc.google_drive_name}")
            print(f"   Document ID: {doc.document_id}")
            print(f"   Google Drive ID: {doc.google_drive_id}")
            
            try:
                # Mark document for reprocessing
                doc.requires_reprocessing = True
                doc.sync_status = "pending"
                db.commit()
                
                # Create a mock file object for the sync service
                file_obj = {
                    "id": doc.google_drive_id,
                    "name": doc.google_drive_name,
                    "mimeType": doc.mime_type,
                    "size": doc.file_size,
                    "modifiedTime": doc.last_modified_drive.isoformat() if doc.last_modified_drive else None
                }
                
                # Process the document
                result = await sync_service.process_drive_change(
                    file_id=doc.google_drive_id,
                    file_name=doc.google_drive_name,
                    file_obj=file_obj,
                    webhook_headers={"resync": "true"}
                )
                
                if result.get("success"):
                    print(f"   ✅ Successfully re-synced")
                    print(f"   📊 Chunks: {result.get('chunks_created', 'N/A')}")
                    success_count += 1
                else:
                    print(f"   ❌ Failed to re-sync: {result.get('error', 'Unknown error')}")
                    error_count += 1
                
            except Exception as e:
                print(f"   ❌ Error re-syncing: {str(e)}")
                error_count += 1
        
        db.close()
        
        print(f"\n📊 RE-SYNC SUMMARY:")
        print(f"   ✅ Successful: {success_count}")
        print(f"   ❌ Failed: {error_count}")
        print(f"   📄 Total: {len(active_docs)}")
        
        return error_count == 0
        
    except Exception as e:
        print(f"❌ Re-sync failed: {e}")
        return False

async def verify_resync():
    """Verify that re-sync worked"""
    print(f"\n🔍 VERIFYING RE-SYNC RESULTS")
    print("-" * 40)
    
    try:
        from app.services.rag_pipeline.vector_store import AdvancedVectorStoreManager
        
        # Check vector store
        vector_store = AdvancedVectorStoreManager()
        stats = await vector_store.get_collection_stats()
        
        total_vectors = sum(stat.get('vector_count', 0) for stat in stats.values())
        
        # Check database
        engine = create_engine(settings.DATABASE_URL)
        with engine.connect() as conn:
            result = conn.execute(text("SELECT SUM(chunks_count) as total FROM documents WHERE is_active = 1"))
            db_chunks = result.fetchone().total or 0
        
        print(f"   📊 Database Chunks: {db_chunks}")
        print(f"   📊 Vector Store Chunks: {total_vectors}")
        
        if db_chunks == total_vectors and total_vectors > 0:
            print("   ✅ Database and Vector Store are now in sync!")
            return True
        elif total_vectors == 0:
            print("   ⚠️ No vectors found in vector store")
            return False
        else:
            print("   ⚠️ Still a mismatch between Database and Vector Store")
            return False
        
    except Exception as e:
        print(f"   ❌ Verification failed: {e}")
        return False

async def main():
    """Main function"""
    print("🚀 DOCUMENT RE-SYNC TOOL")
    print("=" * 60)
    
    # Confirm action
    print("This will re-process all active documents and upload them to vector store.")
    response = input("Continue? (y/N): ")
    if response.lower() != 'y':
        print("👋 Operation cancelled.")
        return 0
    
    # Re-sync documents
    success = await resync_all_documents()
    
    if success:
        # Verify results
        verified = await verify_resync()
        
        if verified:
            print("\n🎉 Re-sync completed successfully!")
            print("📡 All documents are now properly stored in vector database.")
            return 0
        else:
            print("\n⚠️ Re-sync completed but verification failed.")
            print("📡 Check the logs for any issues.")
            return 1
    else:
        print("\n❌ Re-sync failed!")
        return 1

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
