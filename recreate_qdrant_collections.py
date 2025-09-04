#!/usr/bin/env python3
"""
Script to recreate Qdrant collections with proper indexes for cleanup_tag and google_drive_id.
This fixes the "Index required but not found" error during vector deletion.
"""

import asyncio
import sys
from app.services.rag_pipeline.vector_store import AdvancedVectorStoreManager

async def recreate_collections():
    """Recreate Qdrant collections with proper indexes"""
    print("🔄 Recreating Qdrant collections with proper indexes...")
    
    try:
        # Initialize vector store manager
        vector_store = AdvancedVectorStoreManager()
        
        if vector_store.use_memory_store:
            print("⚠️ Using memory store, no collection recreation needed")
            return True
        
        # Get collection names
        collection_names = list(vector_store.collections.keys())
        print(f"📋 Collections to recreate: {collection_names}")
        
        # Delete existing collections
        for collection_name in collection_names:
            try:
                await vector_store.client.delete_collection(collection_name)
                print(f"🗑️ Deleted existing collection: {collection_name}")
            except Exception as e:
                print(f"⚠️ Could not delete collection {collection_name}: {e}")
        
        # Reinitialize to create collections with proper indexes
        vector_store.initialized = False
        await vector_store.initialize()
        
        print("✅ Collections recreated successfully with proper indexes!")
        
        # Verify collections exist
        stats = await vector_store.get_collection_stats()
        print("\n📊 Collection Status:")
        for collection_name, stat in stats.items():
            print(f"   {collection_name}: {stat['vector_count']} vectors, status: {stat['status']}")
        
        return True
        
    except Exception as e:
        print(f"❌ Failed to recreate collections: {e}")
        return False

async def main():
    """Main function"""
    print("🚀 Qdrant Collection Recreation Tool")
    print("=" * 50)
    
    # Confirm action
    response = input("This will delete all existing vectors and recreate collections. Continue? (y/N): ")
    if response.lower() != 'y':
        print("👋 Operation cancelled.")
        return 0
    
    # Recreate collections
    success = await recreate_collections()
    
    if success:
        print("\n🎉 Collection recreation completed!")
        print("📡 Vector deletion will now work properly.")
        return 0
    else:
        print("\n❌ Collection recreation failed!")
        return 1

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
