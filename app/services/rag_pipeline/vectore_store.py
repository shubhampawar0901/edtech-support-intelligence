"""
Advanced vector store manager for the Support Quality Intelligence system.
Manages multiple collections with optimized configurations for different content types.
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timezone

try:
    from qdrant_client import AsyncQdrantClient
    from qdrant_client.models import (
        VectorParams,
        Distance,
        CollectionInfo,
        PointStruct,
        Filter,
        FieldCondition,
        MatchValue,
        SearchParams
    )
    QDRANT_AVAILABLE = True
except ImportError:
    QDRANT_AVAILABLE = False

import uuid
from app.config import settings
from app.services.rag_pipeline.embedding_manager import EmbeddedChunk
from app.services.rag_pipeline.memory_vector_store import MemoryVectorStore, MemorySearchParams

logger = logging.getLogger(__name__)


@dataclass
class CollectionConfig:
    """Configuration for a vector collection"""
    name: str
    embedding_model: str
    dimensions: int
    distance_metric: Distance
    index_config: Dict[str, Any]
    content_types: List[str]
    optimization_target: str
    metadata_indexes: List[str]


@dataclass
class SearchParams:
    """Parameters for vector search"""
    limit: int = 20
    score_threshold: float = 0.7
    ef: Optional[int] = None
    exact: bool = False


@dataclass
class SearchResult:
    """Vector search result"""
    id: str
    content: str
    score: float
    metadata: Dict[str, Any]


class AdvancedVectorStoreManager:
    """
    Advanced vector store manager with multi-collection support and intelligent routing
    for different content types.
    """
    
    def __init__(self):
        """Initialize the vector store manager"""
        # Check if we should use memory store based on configuration and availability
        self.use_memory_store = (
            settings.VECTOR_STORE_TYPE.lower() == "memory" or not QDRANT_AVAILABLE
        )
        
        if self.use_memory_store:
            logger.warning("Qdrant not available, using in-memory vector store")
            self.client = MemoryVectorStore()
        else:
            try:
                # Check if using Qdrant Cloud (has API key and HTTPS)
                if settings.VECTOR_STORE_API_KEY and getattr(settings, 'VECTOR_STORE_USE_HTTPS', True):
                    # Qdrant Cloud configuration - don't include port for cloud URLs
                    logger.info(f"Attempting to connect to Qdrant Cloud at {settings.VECTOR_STORE_HOST}")
                    self.client = AsyncQdrantClient(
                        url=f"https://{settings.VECTOR_STORE_HOST}",
                        api_key=settings.VECTOR_STORE_API_KEY,
                        timeout=30  # 30 second timeout
                    )
                    logger.info(f"Connected to Qdrant Cloud at {settings.VECTOR_STORE_HOST}")
                else:
                    # Local Qdrant configuration
                    logger.info(f"Attempting to connect to local Qdrant at {settings.VECTOR_STORE_HOST}:{settings.VECTOR_STORE_PORT}")
                    self.client = AsyncQdrantClient(
                        host=settings.VECTOR_STORE_HOST,
                        port=settings.VECTOR_STORE_PORT,
                        api_key=settings.VECTOR_STORE_API_KEY,
                        timeout=30  # 30 second timeout
                    )
                    logger.info(f"Connected to local Qdrant at {settings.VECTOR_STORE_HOST}:{settings.VECTOR_STORE_PORT}")
                    
            except Exception as e:
                logger.error(f"Failed to connect to Qdrant: {str(e)}")
                logger.error(f"Error type: {type(e).__name__}")
                logger.warning("Falling back to memory vector store")
                self.use_memory_store = True
                # Use singleton instance to maintain data across requests
                self.client = MemoryVectorStore()  # This will return the singleton instance
        
        self.collections = self._setup_collections()
        self.initialized = False
        
        store_type = "memory" if self.use_memory_store else "qdrant"
        logger.info(f"Advanced vector store manager initialized with {store_type} backend")
    
    def _setup_collections(self) -> Dict[str, CollectionConfig]:
        """Setup optimized collections based on content characteristics"""
        return {
            # High-precision factual data
            "factual_precise": CollectionConfig(
                name="factual_precise",
                embedding_model=settings.EMBEDDING_MODEL,
                dimensions=settings.EMBEDDING_DIMENSIONS,
                distance_metric=Distance.COSINE,
                index_config={
                    "m": 32,  # Higher connectivity for precision
                    "ef_construct": 400,  # More thorough construction
                    "ef": 200  # Higher search quality
                },
                content_types=["course_catalog", "fee_structure", "placement_data"],
                optimization_target="precision",
                metadata_indexes=["document_type", "last_updated", "content_density", "contains_numbers", "cleanup_tag", "google_drive_id"]
            ),
            
            # Fast retrieval for guidelines and policies
            "guidelines_fast": CollectionConfig(
                name="guidelines_fast",
                embedding_model=settings.EMBEDDING_MODEL,
                dimensions=settings.EMBEDDING_DIMENSIONS,
                distance_metric=Distance.COSINE,
                index_config={
                    "m": 16,  # Lower connectivity for speed
                    "ef_construct": 200,
                    "ef": 128  # Faster search
                },
                content_types=["assessment_policies", "support_guidelines", "procedures"],
                optimization_target="speed",
                metadata_indexes=["document_type", "policy_type", "compliance_level", "cleanup_tag", "google_drive_id"]
            ),
            
            # Contextual knowledge and narratives
            "contextual_knowledge": CollectionConfig(
                name="contextual_knowledge",
                embedding_model=settings.EMBEDDING_MODEL,
                dimensions=settings.EMBEDDING_DIMENSIONS,
                distance_metric=Distance.COSINE,
                index_config={
                    "m": 24,  # Balanced configuration
                    "ef_construct": 300,
                    "ef": 150
                },
                content_types=["instructor_profiles", "success_stories", "general_info"],
                optimization_target="balanced",
                metadata_indexes=["document_type", "content_category", "narrative_type", "cleanup_tag", "google_drive_id"]
            )
        }
    
    async def initialize(self):
        """Initialize collections if they don't exist"""
        if self.initialized:
            return
        
        logger.info("Initializing vector store collections")
        
        try:
            if self.use_memory_store:
                # Memory store initialization
                await self.client.initialize()
            else:
                # Qdrant initialization - test connection first
                logger.info("Testing Qdrant connection...")
                existing_collections = await self.client.get_collections()
                logger.info(f"Qdrant connection successful! Found {len(existing_collections.collections)} collections")
                
                existing_names = {col.name for col in existing_collections.collections}
                
                # Create missing collections
                for collection_name, config in self.collections.items():
                    if collection_name not in existing_names:
                        await self._create_collection(config)
                        logger.info(f"Created collection: {collection_name}")
                    else:
                        logger.info(f"Collection already exists: {collection_name}")
            
            self.initialized = True
            logger.info("Vector store initialization complete")
            
        except Exception as e:
            logger.error(f"Failed to initialize vector store: {str(e)}")
            
            # Fallback to memory store
            if not self.use_memory_store:
                logger.warning("Falling back to memory vector store")
                self.use_memory_store = True
                self.client = MemoryVectorStore()
                await self.client.initialize()
                self.initialized = True
            else:
                raise
    
    async def _create_collection(self, config: CollectionConfig):
        """Create a new collection with the specified configuration"""
        vector_params = VectorParams(
            size=config.dimensions,
            distance=config.distance_metric
        )
        
        await self.client.create_collection(
            collection_name=config.name,
            vectors_config=vector_params
        )
        
        # Create indexes for metadata fields
        for field in config.metadata_indexes:
            try:
                await self.client.create_payload_index(
                    collection_name=config.name,
                    field_name=field,
                    field_schema="keyword"  # Default to keyword index
                )
            except Exception as e:
                logger.warning(f"Failed to create index for {field} in {config.name}: {str(e)}")
    
    async def upsert_chunks(self, chunks: List[EmbeddedChunk]) -> Dict[str, int]:
        """
        Upsert embedded chunks into appropriate collections.
        
        Args:
            chunks: List of embedded chunks to store
            
        Returns:
            Dictionary with collection names and count of chunks stored
        """
        await self.initialize()
        logger.info(f"Upserting {len(chunks)} chunks to vector store")
        
        if self.use_memory_store:
            # Use memory store upsert
            return await self.client.upsert_chunks(chunks)
        else:
            # Use Qdrant upsert
            # Group chunks by target collection
            collection_chunks = {}
            for chunk in chunks:
                collection = self._determine_target_collection(chunk)
                if collection not in collection_chunks:
                    collection_chunks[collection] = []
                collection_chunks[collection].append(chunk)
            
            # Upsert to each collection and populate chunk metadata
            upsert_counts = {}
            for collection_name, chunk_list in collection_chunks.items():
                try:
                    points = self._prepare_points(chunk_list)
                    await self.client.upsert(
                        collection_name=collection_name,
                        points=points
                    )
                    
                    # Populate collection_name and point_id in embedded chunks for database storage
                    for i, chunk in enumerate(chunk_list):
                        chunk.collection_name = collection_name
                        chunk.point_id = points[i].id if hasattr(points[i], 'id') else chunk.chunk_id
                    
                    upsert_counts[collection_name] = len(chunk_list)
                    logger.info(f"Upserted {len(chunk_list)} chunks to {collection_name}")
                    
                except Exception as e:
                    logger.error(f"Failed to upsert to {collection_name}: {str(e)}")
                    upsert_counts[collection_name] = 0
            
            return upsert_counts
    
    def _determine_target_collection(self, chunk: EmbeddedChunk) -> str:
        """Determine the best collection for a chunk based on its metadata"""
        document_type = chunk.metadata.get("document_type", "general")
        content_density = chunk.metadata.get("content_density", "mixed")
        
        # Route to factual_precise for numerical and factual content
        if (document_type in ["course_catalog", "fee_structure", "placement_data"] or 
            content_density == "factual_dense"):
            return "factual_precise"
        
        # Route to guidelines_fast for policies and procedures
        elif document_type in ["assessment_policies", "support_guidelines", "procedures"]:
            return "guidelines_fast"
        
        # Route to contextual_knowledge for everything else
        else:
            return "contextual_knowledge"
    
    def _prepare_points(self, chunks: List[EmbeddedChunk]) -> List[PointStruct]:
        """Prepare Qdrant points from embedded chunks"""
        points = []
        for chunk in chunks:
            point_id = chunk.chunk_id or str(uuid.uuid4())
            
            point = PointStruct(
                id=point_id,
                vector=chunk.embedding,
                payload={
                    "content": chunk.content,
                    "embedding_model": chunk.embedding_model,
                    "preprocessing_applied": chunk.preprocessing_applied,
                    **chunk.metadata
                }
            )
            points.append(point)
        
        return points
    
    async def search(
        self,
        query_embedding: List[float],
        collections: Optional[List[str]] = None,
        search_params: Optional[SearchParams] = None,
        filters: Optional[Dict[str, Any]] = None
    ) -> List[SearchResult]:
        """
        Search for similar vectors across collections.
        
        Args:
            query_embedding: Query vector for similarity search
            collections: List of collections to search (None for all)
            search_params: Search parameters
            filters: Metadata filters
            
        Returns:
            List of search results sorted by score
        """
        await self.initialize()
        
        if search_params is None:
            search_params = SearchParams()
        
        if collections is None:
            collections = list(self.collections.keys())
        
        all_results = []
        
        if self.use_memory_store:
            # Use memory store search
            memory_params = MemorySearchParams(
                limit=search_params.limit,
                score_threshold=search_params.score_threshold
            )
            
            memory_results = await self.client.search(
                query_embedding=query_embedding,
                collections=collections,
                search_params=memory_params,
                filters=filters
            )
            
            # Convert memory results to SearchResult format
            for result in memory_results:
                search_result = SearchResult(
                    id=result.id,
                    content=result.content,
                    score=result.score,
                    metadata=result.metadata
                )
                all_results.append(search_result)
        
        else:
            # Use Qdrant search
            for collection_name in collections:
                if collection_name not in self.collections:
                    continue
                
                try:
                    # Build search request
                    search_request = {
                        "collection_name": collection_name,
                        "query_vector": query_embedding,
                        "limit": search_params.limit,
                        "score_threshold": search_params.score_threshold
                    }
                    
                    # Add filters if provided
                    if filters:
                        filter_conditions = []
                        for field, value in filters.items():
                            condition = FieldCondition(
                                key=field,
                                match=MatchValue(value=value)
                            )
                            filter_conditions.append(condition)
                        
                        if filter_conditions:
                            search_request["query_filter"] = Filter(must=filter_conditions)
                    
                    # Add search params if provided
                    if search_params.ef:
                        search_request["search_params"] = SearchParams(ef=search_params.ef, exact=search_params.exact)
                    
                    # Perform search
                    search_results = await self.client.search(**search_request)
                    
                    # Convert to SearchResult format
                    for result in search_results:
                        search_result = SearchResult(
                            id=str(result.id),
                            content=result.payload.get("content", ""),
                            score=result.score,
                            metadata={
                                "collection": collection_name,
                                **{k: v for k, v in result.payload.items() if k != "content"}
                            }
                        )
                        all_results.append(search_result)
                
                except Exception as e:
                    logger.error(f"Failed to search in collection {collection_name}: {str(e)}")
        
        # Sort by score and return top results
        all_results.sort(key=lambda x: x.score, reverse=True)
        return all_results[:search_params.limit]
    
    async def delete_by_filter(self, cleanup_tag: str, google_drive_id: str) -> Dict[str, int]:
        """
        Delete points from all collections based on metadata filters.
        
        Args:
            cleanup_tag: Cleanup tag to match
            google_drive_id: Google Drive file ID to match
            
        Returns:
            Dictionary with collection names and count of points deleted
        """
        await self.initialize()
        
        if self.use_memory_store:
            # Use memory store deletion
            return await self.client.delete_by_filter(cleanup_tag, google_drive_id)
        else:
            # Use Qdrant deletion
            deletion_counts = {}
            
            for collection_name in self.collections.keys():
                try:
                    # Build filter for deletion
                    filter_conditions = []
                    
                    if cleanup_tag:
                        filter_conditions.append(
                            FieldCondition(key="cleanup_tag", match=MatchValue(value=cleanup_tag))
                        )
                    
                    if google_drive_id:
                        filter_conditions.append(
                            FieldCondition(key="google_drive_id", match=MatchValue(value=google_drive_id))
                        )
                    
                    if filter_conditions:
                        delete_filter = Filter(should=filter_conditions)  # OR condition
                        
                        # Delete points matching filter
                        result = await self.client.delete(
                            collection_name=collection_name,
                            points_selector=delete_filter
                        )
                        
                        deletion_counts[collection_name] = getattr(result, 'points_count', 0)
                        logger.info(f"Deleted {deletion_counts[collection_name]} points from {collection_name}")
                    else:
                        deletion_counts[collection_name] = 0
                
                except Exception as e:
                    logger.error(f"Failed to delete from collection {collection_name}: {str(e)}")
                    deletion_counts[collection_name] = 0
            
            return deletion_counts
    
    async def get_collection_stats(self) -> Dict[str, Any]:
        """Get statistics about all collections"""
        await self.initialize()
        
        if self.use_memory_store:
            return await self.client.get_collection_stats()
        else:
            stats = {}
            for collection_name in self.collections.keys():
                try:
                    collection_info = await self.client.get_collection(collection_name)
                    stats[collection_name] = {
                        "points_count": collection_info.points_count,
                        "vectors_count": collection_info.vectors_count,
                        "status": collection_info.status,
                        "config": self.collections[collection_name].__dict__
                    }
                except Exception as e:
                    logger.error(f"Failed to get stats for {collection_name}: {str(e)}")
                    stats[collection_name] = {
                        "points_count": 0,
                        "vectors_count": 0,
                        "status": "error",
                        "error": str(e)
                    }
            
            return stats
    
    async def close(self):
        """Close the vector store connection"""
        if hasattr(self.client, 'close'):
            await self.client.close()
        logger.info("Vector store connection closed")

