#!/usr/bin/env python3
"""
Script to add missing indexes to existing Qdrant collections.
This fixes the "Index required but not found" error during vector deletion.
"""

import asyncio
import sys
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import PayloadSchemaType
from app.config.settings import Settings
settings = Settings()

async def add_missing_indexes():
    """Add missing indexes to existing Qdrant collections"""
    print("🔄 Adding missing indexes to Qdrant collections...")
    
    try:
        # Connect to Qdrant
        client = AsyncQdrantClient(
            url=f"https://{settings.VECTOR_STORE_HOST}",
            api_key=settings.VECTOR_STORE_API_KEY,
            timeout=30
        )
        
        # Collections to update
        collections = ["factual_precise", "guidelines_fast", "contextual_knowledge"]
        
        # Indexes to add
        indexes_to_add = ["cleanup_tag", "google_drive_id"]
        
        for collection_name in collections:
            print(f"\n📋 Updating collection: {collection_name}")
            
            for index_field in indexes_to_add:
                try:
                    # Create payload index
                    await client.create_payload_index(
                        collection_name=collection_name,
                        field_name=index_field,
                        field_schema=PayloadSchemaType.KEYWORD
                    )
                    print(f"   ✅ Added index for '{index_field}'")
                    
                except Exception as e:
                    if "already exists" in str(e).lower():
                        print(f"   ⚠️ Index '{index_field}' already exists")
                    else:
                        print(f"   ❌ Failed to add index '{index_field}': {e}")
        
        print("\n✅ Index addition completed!")
        return True
        
    except Exception as e:
        print(f"❌ Failed to add indexes: {e}")
        return False

async def main():
    """Main function"""
    print("🚀 Qdrant Index Addition Tool")
    print("=" * 50)
    
    # Add indexes
    success = await add_missing_indexes()
    
    if success:
        print("\n🎉 Index addition completed!")
        print("📡 Vector deletion will now work properly.")
        return 0
    else:
        print("\n❌ Index addition failed!")
        return 1

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
