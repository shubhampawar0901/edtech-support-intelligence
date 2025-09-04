from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, Float, JSON, ForeignKey, Index
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.base import Base


class Document(Base):
    """Document model for tracking Google Drive documents and sync status."""
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True)
    google_drive_id = Column(String(255), nullable=False, unique=True, index=True)
    google_drive_name = Column(String(500), nullable=False)
    google_drive_path = Column(Text, nullable=True)
    document_id = Column(String(255), nullable=False, unique=True, index=True)
    document_type = Column(String(100), nullable=True)
    mime_type = Column(String(100), nullable=True)
    file_size = Column(Integer, nullable=True)
    content_hash = Column(String(64), nullable=True)
    last_modified_drive = Column(DateTime, nullable=True)
    version = Column(Integer, default=1)
    sync_status = Column(String(50), default='pending')
    last_sync_attempt = Column(DateTime, nullable=True)
    last_successful_sync = Column(DateTime, nullable=True)
    sync_error_message = Column(Text, nullable=True)
    sync_retry_count = Column(Integer, default=0)
    chunks_count = Column(Integer, default=0)
    embeddings_count = Column(Integer, default=0)
    collections_stored = Column(JSON, nullable=True)
    processing_time_seconds = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    deleted_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True)
    requires_reprocessing = Column(Boolean, default=False)

    chunks = relationship("DocumentChunk", back_populates="document", cascade="all, delete-orphan")
    sync_logs = relationship("DocumentSyncLog", back_populates="document", cascade="all, delete-orphan")

    __table_args__ = (
        Index('idx_documents_sync_status', 'sync_status'),
        Index('idx_documents_last_modified', 'last_modified_drive'),
        Index('idx_documents_document_type', 'document_type'),
        Index('idx_documents_active_status', 'is_active', 'sync_status'),
    )

    def __repr__(self):
        return f"<Document(id={self.id}, name='{self.google_drive_name}', status='{self.sync_status}')>"


class DocumentChunk(Base):
    """Document chunk model for tracking individual chunks and vector storage."""
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    chunk_id = Column(String(255), nullable=False, unique=True, index=True)
    chunk_index = Column(Integer, nullable=False)
    content_preview = Column(Text, nullable=True)
    content_hash = Column(String(64), nullable=True)
    chunk_size = Column(Integer, nullable=True)
    vector_collection = Column(String(100), nullable=True)
    vector_point_id = Column(String(255), nullable=True)
    embedding_model = Column(String(100), nullable=True)
    chunk_type = Column(String(50), nullable=True)
    content_density = Column(String(50), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    document = relationship("Document", back_populates="chunks")

    __table_args__ = (
        Index('idx_chunks_document_id', 'document_id'),
        Index('idx_chunks_vector_collection', 'vector_collection'),
        Index('idx_chunks_chunk_index', 'document_id', 'chunk_index'),
    )

    def __repr__(self):
        return f"<DocumentChunk(id={self.id}, chunk_id='{self.chunk_id}', collection='{self.vector_collection}')>"


class DocumentSyncLog(Base):
    """Audit log for document synchronization operations."""
    __tablename__ = "document_sync_logs"

    id = Column(Integer, primary_key=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    operation_type = Column(String(50), nullable=False)
    sync_status = Column(String(50), nullable=False)
    changes_detected = Column(JSON, nullable=True)
    content_hash_before = Column(String(64), nullable=True)
    content_hash_after = Column(String(64), nullable=True)
    chunks_created = Column(Integer, default=0)
    chunks_updated = Column(Integer, default=0)
    chunks_deleted = Column(Integer, default=0)
    embeddings_generated = Column(Integer, default=0)
    processing_time_seconds = Column(Float, nullable=True)
    download_time_seconds = Column(Float, nullable=True)
    embedding_time_seconds = Column(Float, nullable=True)
    vector_store_time_seconds = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)
    error_details = Column(JSON, nullable=True)
    retry_count = Column(Integer, default=0)
    triggered_by = Column(String(100), nullable=True)
    webhook_headers = Column(JSON, nullable=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)

    document = relationship("Document", back_populates="sync_logs")

    __table_args__ = (
        Index('idx_sync_logs_document_id', 'document_id'),
        Index('idx_sync_logs_operation_type', 'operation_type'),
        Index('idx_sync_logs_sync_status', 'sync_status'),
        Index('idx_sync_logs_started_at', 'started_at'),
    )

    def __repr__(self):
        return f"<DocumentSyncLog(id={self.id}, operation='{self.operation_type}', status='{self.sync_status}')>"