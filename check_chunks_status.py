#!/usr/bin/env python3
"""
Script to check chunk registration status in database and vector store.
Shows documents, chunks, sync logs, and vector store statistics.
"""

import asyncio
import sys
from datetime import datetime
from sqlalchemy import create_engine, text
from app.config.settings import Settings
from app.services.rag_pipeline.vector_store import AdvancedVectorStoreManager

settings = Settings()

def check_database_status():
    """Check database for documents, chunks, and logs"""
    print("📊 DATABASE STATUS CHECK")
    print("=" * 50)
    
    try:
        # Create database connection
        engine = create_engine(settings.DATABASE_URL)
        
        with engine.connect() as conn:
            # Check documents
            print("\n📄 RECENT DOCUMENTS:")
            result = conn.execute(text("""
                SELECT id, google_drive_id, google_drive_name, document_id, 
                       document_type, chunks_count, embeddings_count, sync_status, 
                       created_at, updated_at
                FROM documents 
                ORDER BY created_at DESC 
                LIMIT 10
            """))
            
            documents = result.fetchall()
            if documents:
                for doc in documents:
                    print(f"   📋 {doc.google_drive_name}")
                    print(f"      ID: {doc.document_id}")
                    print(f"      Drive ID: {doc.google_drive_id}")
                    print(f"      Type: {doc.document_type}")
                    print(f"      Chunks: {doc.chunks_count}")
                    print(f"      Embeddings: {doc.embeddings_count}")
                    print(f"      Status: {doc.sync_status}")
                    print(f"      Created: {doc.created_at}")
                    print()
            else:
                print("   ⚠️ No documents found")
            
            # Check document chunks
            print("\n🧩 RECENT CHUNKS:")
            result = conn.execute(text("""
                SELECT dc.id, dc.document_id, dc.chunk_id, dc.chunk_index, 
                       dc.vector_collection, d.google_drive_name
                FROM document_chunks dc
                JOIN documents d ON dc.document_id = d.id
                ORDER BY dc.id DESC 
                LIMIT 20
            """))
            
            chunks = result.fetchall()
            if chunks:
                for chunk in chunks:
                    print(f"   🧩 Chunk {chunk.chunk_index} of {chunk.google_drive_name}")
                    print(f"      Chunk ID: {chunk.chunk_id}")
                    print(f"      Collection: {chunk.vector_collection}")
                    print()
            else:
                print("   ⚠️ No chunks found")
            
            # Check sync logs
            print("\n📋 RECENT SYNC LOGS:")
            result = conn.execute(text("""
                SELECT dsl.id, dsl.operation_type, dsl.sync_status, dsl.chunks_created,
                       dsl.embeddings_generated, dsl.processing_time_seconds, dsl.created_at,
                       d.google_drive_name
                FROM document_sync_logs dsl
                JOIN documents d ON dsl.document_id = d.id
                ORDER BY dsl.created_at DESC 
                LIMIT 10
            """))
            
            logs = result.fetchall()
            if logs:
                for log in logs:
                    print(f"   📝 {log.operation_type.upper()} - {log.google_drive_name}")
                    print(f"      Status: {log.sync_status}")
                    print(f"      Chunks: {log.chunks_created}")
                    print(f"      Embeddings: {log.embeddings_generated}")
                    print(f"      Time: {log.processing_time_seconds}s")
                    print(f"      Date: {log.created_at}")
                    print()
            else:
                print("   ⚠️ No sync logs found")
            
            # Summary statistics
            print("\n📈 SUMMARY STATISTICS:")
            
            # Total documents
            result = conn.execute(text("SELECT COUNT(*) as count FROM documents WHERE is_active = 1"))
            doc_count = result.fetchone().count
            print(f"   📄 Active Documents: {doc_count}")
            
            # Total chunks
            result = conn.execute(text("SELECT COUNT(*) as count FROM document_chunks"))
            chunk_count = result.fetchone().count
            print(f"   🧩 Total Chunks: {chunk_count}")
            
            # Documents by status
            result = conn.execute(text("""
                SELECT sync_status, COUNT(*) as count 
                FROM documents 
                WHERE is_active = 1 
                GROUP BY sync_status
            """))
            status_counts = result.fetchall()
            print(f"   📊 Documents by Status:")
            for status in status_counts:
                print(f"      {status.sync_status}: {status.count}")
            
            # Documents by type
            result = conn.execute(text("""
                SELECT document_type, COUNT(*) as count 
                FROM documents 
                WHERE is_active = 1 
                GROUP BY document_type
            """))
            type_counts = result.fetchall()
            print(f"   📊 Documents by Type:")
            for doc_type in type_counts:
                print(f"      {doc_type.document_type}: {doc_type.count}")
        
        return True
        
    except Exception as e:
        print(f"❌ Database check failed: {e}")
        return False

async def check_vector_store_status():
    """Check vector store for chunk statistics"""
    print("\n🔍 VECTOR STORE STATUS CHECK")
    print("=" * 50)
    
    try:
        # Initialize vector store
        vector_store = AdvancedVectorStoreManager()
        
        if vector_store.use_memory_store:
            print("⚠️ Using memory store - no persistent statistics available")
            return True
        
        # Get collection statistics
        stats = await vector_store.get_collection_stats()
        
        print("\n📊 QDRANT COLLECTION STATISTICS:")
        total_vectors = 0
        for collection_name, stat in stats.items():
            vector_count = stat.get('vector_count', 0)
            status = stat.get('status', 'unknown')
            total_vectors += vector_count
            
            print(f"   📋 {collection_name}:")
            print(f"      Vectors: {vector_count}")
            print(f"      Status: {status}")
            print()
        
        print(f"   🎯 Total Vectors Across All Collections: {total_vectors}")
        
        return True
        
    except Exception as e:
        print(f"❌ Vector store check failed: {e}")
        return False

def check_recent_activity():
    """Check recent webhook and processing activity"""
    print("\n⚡ RECENT ACTIVITY CHECK")
    print("=" * 50)
    
    try:
        engine = create_engine(settings.DATABASE_URL)
        
        with engine.connect() as conn:
            # Recent sync attempts
            print("\n🔄 RECENT SYNC ATTEMPTS (Last 24 hours):")
            result = conn.execute(text("""
                SELECT dsl.operation_type, dsl.sync_status, dsl.error_message,
                       dsl.created_at, d.google_drive_name
                FROM document_sync_logs dsl
                JOIN documents d ON dsl.document_id = d.id
                WHERE dsl.created_at >= DATE_SUB(NOW(), INTERVAL 24 HOUR)
                ORDER BY dsl.created_at DESC
                LIMIT 20
            """))
            
            recent_logs = result.fetchall()
            if recent_logs:
                for log in recent_logs:
                    status_icon = "✅" if log.sync_status == "completed" else "❌" if log.sync_status == "failed" else "🔄"
                    print(f"   {status_icon} {log.operation_type.upper()} - {log.google_drive_name}")
                    print(f"      Status: {log.sync_status}")
                    if log.error_message:
                        print(f"      Error: {log.error_message}")
                    print(f"      Time: {log.created_at}")
                    print()
            else:
                print("   ⚠️ No recent activity found")
            
            # Failed operations
            print("\n❌ FAILED OPERATIONS (Last 7 days):")
            result = conn.execute(text("""
                SELECT dsl.operation_type, dsl.error_message, dsl.created_at, d.google_drive_name
                FROM document_sync_logs dsl
                JOIN documents d ON dsl.document_id = d.id
                WHERE dsl.sync_status = 'failed' 
                AND dsl.created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                ORDER BY dsl.created_at DESC
                LIMIT 10
            """))
            
            failed_logs = result.fetchall()
            if failed_logs:
                for log in failed_logs:
                    print(f"   ❌ {log.operation_type.upper()} - {log.google_drive_name}")
                    print(f"      Error: {log.error_message}")
                    print(f"      Time: {log.created_at}")
                    print()
            else:
                print("   ✅ No failed operations found")
        
        return True
        
    except Exception as e:
        print(f"❌ Recent activity check failed: {e}")
        return False

async def main():
    """Main function"""
    print("🚀 CHUNK REGISTRATION STATUS CHECKER")
    print("=" * 60)
    print(f"🕐 Check Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Check database
    db_success = check_database_status()
    
    # Check vector store
    vs_success = await check_vector_store_status()
    
    # Check recent activity
    activity_success = check_recent_activity()
    
    print("\n" + "=" * 60)
    if db_success and vs_success and activity_success:
        print("✅ All checks completed successfully!")
        return 0
    else:
        print("❌ Some checks failed!")
        return 1

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
