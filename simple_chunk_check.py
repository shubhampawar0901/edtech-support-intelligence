#!/usr/bin/env python3
"""
Simple script to check chunk registration status.
"""

import asyncio
import sys
from sqlalchemy import create_engine, text
from app.config.settings import Settings
from app.services.rag_pipeline.vector_store import AdvancedVectorStoreManager

settings = Settings()

def check_documents_and_chunks():
    """Check documents and chunks in database"""
    print("📊 CHUNK REGISTRATION STATUS")
    print("=" * 50)
    
    try:
        engine = create_engine(settings.DATABASE_URL)
        
        with engine.connect() as conn:
            # Check active documents
            print("\n📄 ACTIVE DOCUMENTS:")
            result = conn.execute(text("""
                SELECT google_drive_name, document_id, document_type, 
                       chunks_count, embeddings_count, sync_status, created_at
                FROM documents 
                WHERE is_active = 1
                ORDER BY created_at DESC
            """))
            
            documents = result.fetchall()
            if documents:
                for doc in documents:
                    status_icon = "✅" if doc.sync_status == "synced" else "🔄" if doc.sync_status == "pending" else "❌"
                    print(f"   {status_icon} {doc.google_drive_name}")
                    print(f"      Document ID: {doc.document_id}")
                    print(f"      Type: {doc.document_type}")
                    print(f"      Chunks: {doc.chunks_count}")
                    print(f"      Embeddings: {doc.embeddings_count}")
                    print(f"      Status: {doc.sync_status}")
                    print(f"      Created: {doc.created_at}")
                    print()
            else:
                print("   ⚠️ No active documents found")
            
            # Check total chunks
            print("\n🧩 CHUNK SUMMARY:")
            result = conn.execute(text("""
                SELECT COUNT(*) as total_chunks,
                       COUNT(DISTINCT document_id) as documents_with_chunks
                FROM document_chunks
            """))
            
            chunk_summary = result.fetchone()
            print(f"   📊 Total Chunks in Database: {chunk_summary.total_chunks}")
            print(f"   📄 Documents with Chunks: {chunk_summary.documents_with_chunks}")
            
            # Check chunks by document
            print("\n📋 CHUNKS BY DOCUMENT:")
            result = conn.execute(text("""
                SELECT d.google_drive_name, d.document_id, COUNT(dc.id) as chunk_count
                FROM documents d
                LEFT JOIN document_chunks dc ON d.id = dc.document_id
                WHERE d.is_active = 1
                GROUP BY d.id, d.google_drive_name, d.document_id
                ORDER BY chunk_count DESC
            """))
            
            chunk_counts = result.fetchall()
            for doc in chunk_counts:
                print(f"   📄 {doc.google_drive_name}")
                print(f"      Document ID: {doc.document_id}")
                print(f"      Chunks: {doc.chunk_count}")
                print()
        
        return True
        
    except Exception as e:
        print(f"❌ Database check failed: {e}")
        return False

async def check_vector_store():
    """Check vector store statistics"""
    print("\n🔍 VECTOR STORE STATUS:")
    print("-" * 30)
    
    try:
        vector_store = AdvancedVectorStoreManager()
        
        if vector_store.use_memory_store:
            print("⚠️ Using memory store")
            return True
        
        # Get collection statistics
        stats = await vector_store.get_collection_stats()
        
        total_vectors = 0
        for collection_name, stat in stats.items():
            vector_count = stat.get('vector_count', 0)
            total_vectors += vector_count
            print(f"   📋 {collection_name}: {vector_count} vectors")
        
        print(f"\n   🎯 Total Vectors: {total_vectors}")
        
        # Check if vectors match database chunks
        engine = create_engine(settings.DATABASE_URL)
        with engine.connect() as conn:
            result = conn.execute(text("SELECT SUM(chunks_count) as total FROM documents WHERE is_active = 1"))
            db_chunks = result.fetchone().total or 0
            
            print(f"   📊 Database Chunks: {db_chunks}")
            print(f"   📊 Vector Store Chunks: {total_vectors}")
            
            if db_chunks == total_vectors:
                print("   ✅ Database and Vector Store are in sync!")
            else:
                print("   ⚠️ Mismatch between Database and Vector Store")
        
        return True
        
    except Exception as e:
        print(f"❌ Vector store check failed: {e}")
        return False

def check_sync_logs():
    """Check sync logs (with correct column names)"""
    print("\n📋 RECENT SYNC ACTIVITY:")
    print("-" * 30)
    
    try:
        engine = create_engine(settings.DATABASE_URL)
        
        with engine.connect() as conn:
            # First, let's check what columns exist in document_sync_logs
            result = conn.execute(text("DESCRIBE document_sync_logs"))
            columns = [row[0] for row in result.fetchall()]
            print(f"   📊 Available columns: {columns}")
            
            # Use correct column names
            if 'created_at' in columns:
                date_column = 'created_at'
            elif 'timestamp' in columns:
                date_column = 'timestamp'
            else:
                date_column = 'id'  # fallback
            
            result = conn.execute(text(f"""
                SELECT dsl.operation_type, dsl.sync_status, dsl.chunks_created,
                       dsl.embeddings_generated, d.google_drive_name
                FROM document_sync_logs dsl
                JOIN documents d ON dsl.document_id = d.id
                ORDER BY dsl.id DESC
                LIMIT 10
            """))
            
            logs = result.fetchall()
            if logs:
                for log in logs:
                    status_icon = "✅" if log.sync_status == "completed" else "❌" if log.sync_status == "failed" else "🔄"
                    print(f"   {status_icon} {log.operation_type.upper()} - {log.google_drive_name}")
                    print(f"      Status: {log.sync_status}")
                    if hasattr(log, 'chunks_created') and log.chunks_created:
                        print(f"      Chunks: {log.chunks_created}")
                    if hasattr(log, 'embeddings_generated') and log.embeddings_generated:
                        print(f"      Embeddings: {log.embeddings_generated}")
                    print()
            else:
                print("   ⚠️ No sync logs found")
        
        return True
        
    except Exception as e:
        print(f"❌ Sync log check failed: {e}")
        return False

async def main():
    """Main function"""
    print("🚀 SIMPLE CHUNK VERIFICATION TOOL")
    print("=" * 60)
    
    # Check database
    db_success = check_documents_and_chunks()
    
    # Check vector store
    vs_success = await check_vector_store()
    
    # Check sync logs
    log_success = check_sync_logs()
    
    print("\n" + "=" * 60)
    if db_success and vs_success:
        print("✅ Chunk verification completed!")
        
        # Quick summary
        print("\n📋 QUICK SUMMARY:")
        print("   📄 Check documents table for chunk counts")
        print("   🔍 Check vector store for actual vectors")
        print("   📊 Compare counts to verify sync")
        
        return 0
    else:
        print("❌ Some checks failed!")
        return 1

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
