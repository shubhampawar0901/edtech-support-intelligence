#!/usr/bin/env python3
"""
Direct Qdrant check to see actual vector counts.
"""

import asyncio
import sys
from qdrant_client import AsyncQdrantClient
from app.config.settings import Settings

settings = Settings()

async def check_qdrant_directly():
    """Check Qdrant collections directly"""
    print("🔍 DIRECT QDRANT CHECK")
    print("=" * 40)
    
    try:
        # Connect to Qdrant
        client = AsyncQdrantClient(
            url=f"https://{settings.VECTOR_STORE_HOST}",
            api_key=settings.VECTOR_STORE_API_KEY,
            timeout=30
        )
        
        # Get collections
        collections = await client.get_collections()
        print(f"📋 Found {len(collections.collections)} collections")
        
        total_vectors = 0
        
        for collection in collections.collections:
            collection_name = collection.name
            
            # Get collection info
            info = await client.get_collection(collection_name)
            vector_count = getattr(info, 'vectors_count', 0) or 0
            
            print(f"\n📊 Collection: {collection_name}")
            print(f"   Vectors: {vector_count}")
            print(f"   Status: {info.status}")
            
            total_vectors += vector_count
            
            # Get actual count by scrolling through all points
            try:
                actual_count = 0
                next_page_offset = None

                while True:
                    points, next_page_offset = await client.scroll(
                        collection_name=collection_name,
                        limit=100,
                        offset=next_page_offset,
                        with_payload=True
                    )

                    if not points:
                        break

                    actual_count += len(points)

                    if next_page_offset is None:
                        break

                print(f"   📊 Actual vector count (by scroll): {actual_count}")
                total_vectors += actual_count

                # Show sample points
                if actual_count > 0:
                    sample_points, _ = await client.scroll(
                        collection_name=collection_name,
                        limit=3,
                        with_payload=True
                    )

                    print(f"   📄 Sample documents:")
                    for i, point in enumerate(sample_points[:2]):
                        payload = point.payload or {}
                        doc_name = payload.get('document_name', 'Unknown')
                        doc_id = payload.get('document_id', 'Unknown')
                        print(f"      {i+1}. {doc_name} (ID: {doc_id})")
                else:
                    print(f"   ⚠️ No points found in collection")

            except Exception as e:
                print(f"   ❌ Error counting points: {e}")
        
        print(f"\n🎯 TOTAL VECTORS ACROSS ALL COLLECTIONS: {total_vectors}")
        
        return total_vectors > 0
        
    except Exception as e:
        print(f"❌ Direct Qdrant check failed: {e}")
        return False

async def main():
    """Main function"""
    print("🚀 DIRECT QDRANT VERIFICATION")
    print("=" * 50)
    
    success = await check_qdrant_directly()
    
    if success:
        print("\n✅ Vectors found in Qdrant!")
        return 0
    else:
        print("\n⚠️ No vectors found or check failed")
        return 1

if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
