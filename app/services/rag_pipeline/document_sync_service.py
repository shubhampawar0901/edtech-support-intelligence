"""
Document Synchronization Service for Google Drive Integration.
Handles the complete lifecycle of document synchronization between Google Drive and vector database.
"""

import asyncio
import logging
import hashlib
import tempfile
import os
from typing import Dict, Any, Optional, List
from datetime import datetime
from pathlib import Path
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.db.models.documents import Document, DocumentChunk, DocumentSyncLog
from app.services.rag_pipeline.document_processor import DocumentProcessor
from app.utils.drive_client import build_drive_client
from googleapiclient.discovery import Resource

logger = logging.getLogger(__name__)


class DocumentSyncService:
    """
    Comprehensive document synchronization service that manages the complete lifecycle
    of documents from Google Drive to vector database with proper tracking and cleanup.
    """

    def __init__(self):
        """Initialize the document sync service"""
        self.document_processor = DocumentProcessor()
        self.drive_client: Optional[Resource] = None

        # Supported file types for processing
        self.supported_mime_types = {
            'text/plain': '.txt',
            'text/markdown': '.md',
            'application/vnd.google-apps.document': '.docx',  # Google Docs
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
            'application/pdf': '.pdf'
        }

        logger.info("Document sync service initialized")

    def get_drive_client(self) -> Resource:
        """Get or create Google Drive client"""
        if self.drive_client is None:
            self.drive_client = build_drive_client()
        return self.drive_client

    async def initialize(self):
        """Initialize the document processor"""
        await self.document_processor.initialize()
        logger.info("Document sync service ready")

    async def process_drive_change(self, file_obj: Dict[str, Any], webhook_headers: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """
        Process a Google Drive file change event from webhook.

        Args:
            file_obj: Google Drive file object with metadata
            webhook_headers: Headers from the webhook request

        Returns:
            Processing result with status and details
        """
        file_id = file_obj.get("id")
        file_name = file_obj.get("name")
        mime_type = file_obj.get("mimeType")

        logger.info(f"Processing Drive change for file: {file_name} (ID: {file_id})")

        # Check if file type is supported
        if mime_type not in self.supported_mime_types:
            logger.info(f"Skipping unsupported file type: {mime_type}")
            return {
                "success": True,
                "action": "skipped",
                "reason": f"Unsupported file type: {mime_type}"
            }

        db = SessionLocal()
        try:
            # Check if document exists in database
            existing_doc = db.query(Document).filter(Document.google_drive_id == file_id).first()

            if existing_doc:
                return await self._handle_document_update(existing_doc, file_obj, webhook_headers, db)
            else:
                return await self._handle_new_document(file_obj, webhook_headers, db)

        except Exception as e:
            logger.error(f"Failed to process drive change: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "file_id": file_id,
                "file_name": file_name
            }
        finally:
            db.close()
    async def _handle_new_document(self, file_obj: Dict[str, Any], webhook_headers: Optional[Dict[str, str]], db: Session) -> Dict[str, Any]:
        """Handle creation of a new document"""
        file_id = file_obj.get("id")
        file_name = file_obj.get("name")

        logger.info(f"Creating new document: {file_name}")

        # Create document record
        document = Document(
            google_drive_id=file_id,
            google_drive_name=file_name,
            google_drive_path=self._get_file_path(file_obj),
            document_id=self._generate_document_id(file_name, file_id),
            document_type=self._classify_document_type(file_name),
            mime_type=file_obj.get("mimeType"),
            file_size=file_obj.get("size"),
            last_modified_drive=self._parse_drive_timestamp(file_obj.get("modifiedTime")),
            sync_status="pending"
        )

        db.add(document)
        db.commit()
        db.refresh(document)

        # Create sync log
        sync_log = DocumentSyncLog(
            document_id=document.id,
            operation_type="create",
            sync_status="started",
            triggered_by="webhook",
            webhook_headers=webhook_headers or {}
        )
        db.add(sync_log)
        db.commit()

        # Process the document
        result = await self._download_and_process_document(document, sync_log, db)

        return result

    async def _handle_document_update(self, document: Document, file_obj: Dict[str, Any], webhook_headers: Optional[Dict[str, str]], db: Session) -> Dict[str, Any]:
        """Handle update of an existing document"""
        file_name = file_obj.get("name")
        drive_modified_time = self._parse_drive_timestamp(file_obj.get("modifiedTime"))

        logger.info(f"Updating existing document: {file_name}")

        # Check if document has actually changed
        if document.last_modified_drive and drive_modified_time:
            if drive_modified_time <= document.last_modified_drive:
                logger.info(f"Document {file_name} has not changed, skipping")
                return {
                    "success": True,
                    "action": "skipped",
                    "reason": "No changes detected"
                }

        # Update document metadata
        document.google_drive_name = file_name
        document.google_drive_path = self._get_file_path(file_obj)
        document.file_size = file_obj.get("size")
        document.last_modified_drive = drive_modified_time
        document.sync_status = "pending"
        document.requires_reprocessing = True
        document.version += 1

        # Create sync log
        sync_log = DocumentSyncLog(
            document_id=document.id,
            operation_type="update",
            sync_status="started",
            triggered_by="webhook",
            webhook_headers=webhook_headers or {},
            content_hash_before=document.content_hash
        )
        db.add(sync_log)
        db.commit()

        # Process the updated document
        result = await self._download_and_process_document(document, sync_log, db)

        return result

    async def _download_and_process_document(self, document: Document, sync_log: DocumentSyncLog, db: Session) -> Dict[str, Any]:
        """Download document from Google Drive and process it"""
        start_time = datetime.utcnow()

        try:
            # Update document status
            document.sync_status = "processing"
            document.last_sync_attempt = start_time
            db.commit()

            # Download file content
            download_start = datetime.utcnow()
            content = await self._download_file_content(document.google_drive_id, document.mime_type)
            download_time = (datetime.utcnow() - download_start).total_seconds()

            if not content:
                raise Exception("Failed to download file content")

            # Calculate content hash
            content_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()

            # Check if content has actually changed
            if document.content_hash == content_hash:
                logger.info(f"Content unchanged for document: {document.google_drive_name}")
                document.sync_status = "synced"
                sync_log.sync_status = "completed"
                sync_log.completed_at = datetime.utcnow()
                sync_log.download_time_seconds = download_time
                db.commit()

                return {
                    "success": True,
                    "action": "skipped",
                    "reason": "Content unchanged",
                    "document_id": document.document_id
                }

            # Clean up existing chunks if this is an update
            if document.content_hash:  # Document existed before
                await self._cleanup_existing_chunks(document, db)

            # Save content to temporary file for processing
            with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False, encoding='utf-8') as temp_file:
                temp_file.write(content)
                temp_file_path = temp_file.name

            try:
                # Process the document with enhanced metadata for cleanup tracking
                processing_start = datetime.utcnow()
                result = await self.document_processor.process_document_with_metadata(
                    file_path=Path(temp_file_path),
                    google_drive_id=document.google_drive_id,
                    document_name=document.google_drive_name,
                    version=document.version
                )
                processing_time = (datetime.utcnow() - processing_start).total_seconds()

                if result.get("success"):
                    # Update document with processing results
                    document.content_hash = content_hash
                    document.chunks_count = result.get("chunks_created", 0)
                    document.embeddings_count = result.get("embeddings_created", 0)
                    document.collections_stored = result.get("collections_updated", {})
                    document.processing_time_seconds = processing_time
                    document.sync_status = "synced"
                    document.last_successful_sync = datetime.utcnow()
                    document.requires_reprocessing = False
                    document.sync_error_message = None
                    document.sync_retry_count = 0

                    # Update sync log
                    sync_log.sync_status = "completed"
                    sync_log.completed_at = datetime.utcnow()
                    sync_log.content_hash_after = content_hash
                    sync_log.chunks_created = result.get("chunks_created", 0)
                    sync_log.embeddings_generated = result.get("embeddings_created", 0)
                    sync_log.processing_time_seconds = processing_time
                    sync_log.download_time_seconds = download_time

                    # Store chunk information
                    await self._store_chunk_metadata(document, result, db)

                    db.commit()

                    logger.info(f"Successfully processed document: {document.google_drive_name}")
                    return {
                        "success": True,
                        "action": "processed",
                        "document_id": document.document_id,
                        "chunks_created": result.get("chunks_created", 0),
                        "processing_time": processing_time
                    }
                else:
                    raise Exception(result.get("error", "Unknown processing error"))

            finally:
                # Clean up temporary file
                if os.path.exists(temp_file_path):
                    os.unlink(temp_file_path)

        except Exception as e:
            # Handle processing failure
            error_message = str(e)
            logger.error(f"Failed to process document {document.google_drive_name}: {error_message}")

            document.sync_status = "failed"
            document.sync_error_message = error_message
            document.sync_retry_count += 1

            sync_log.sync_status = "failed"
            sync_log.error_message = error_message
            sync_log.completed_at = datetime.utcnow()

            db.commit()

            return {
                "success": False,
                "error": error_message,
                "document_id": document.document_id
            }
    async def _download_file_content(self, file_id: str, mime_type: str) -> Optional[str]:
        """Download file content from Google Drive with proper handling for different file types"""
        try:
            drive = self.get_drive_client()

            if mime_type == 'application/vnd.google-apps.document':
                # Export Google Docs as plain text
                request = drive.files().export_media(fileId=file_id, mimeType='text/plain')
            else:
                # Download other file types directly
                request = drive.files().get_media(fileId=file_id)

            content_bytes = request.execute()

            # Handle different file types based on MIME type
            if isinstance(content_bytes, bytes):
                if mime_type == 'application/pdf':
                    # Extract text from PDF
                    logger.info(f"Extracting text from PDF file: {file_id}")
                    return await self._extract_pdf_text(content_bytes)
                elif mime_type in ['application/vnd.openxmlformats-officedocument.wordprocessingml.document']:
                    # Extract text from DOCX
                    logger.info(f"Extracting text from DOCX file: {file_id}")
                    return await self._extract_docx_text(content_bytes)
                else:
                    # Handle text files
                    try:
                        content = content_bytes.decode('utf-8')
                    except UnicodeDecodeError:
                        try:
                            content = content_bytes.decode('latin-1')
                        except UnicodeDecodeError:
                            content = content_bytes.decode('utf-8', errors='ignore')
                    return content
            else:
                # Non-bytes content
                return str(content_bytes)

        except Exception as e:
            logger.error(f"Failed to download file {file_id}: {str(e)}")
            return None

    async def _extract_pdf_text(self, pdf_bytes: bytes) -> Optional[str]:
        """Extract text from PDF bytes"""
        try:
            import PyPDF2
            import io

            # Create a PDF reader from bytes
            pdf_file = io.BytesIO(pdf_bytes)
            pdf_reader = PyPDF2.PdfReader(pdf_file)

            # Extract text from all pages
            text_content = []
            for page_num in range(len(pdf_reader.pages)):
                page = pdf_reader.pages[page_num]
                text_content.append(page.extract_text())

            # Join all pages with double newlines
            full_text = '\n\n'.join(text_content)

            # Clean up the text
            full_text = full_text.strip()

            if not full_text:
                logger.warning("PDF text extraction resulted in empty content")
                return None

            logger.info(f"Successfully extracted {len(full_text)} characters from PDF")
            return full_text

        except ImportError:
            logger.error("PyPDF2 not installed. Install with: pip install PyPDF2")
            return None
        except Exception as e:
            logger.error(f"Failed to extract PDF text: {str(e)}")
            return None

    async def _extract_docx_text(self, docx_bytes: bytes) -> Optional[str]:
        """Extract text from DOCX bytes"""
        try:
            import docx
            import io

            # Create a document from bytes
            docx_file = io.BytesIO(docx_bytes)
            doc = docx.Document(docx_file)

            # Extract text from all paragraphs
            text_content = []
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    text_content.append(paragraph.text.strip())

            # Join paragraphs with single newlines
            full_text = '\n'.join(text_content)

            if not full_text:
                logger.warning("DOCX text extraction resulted in empty content")
                return None

            logger.info(f"Successfully extracted {len(full_text)} characters from DOCX")
            return full_text

        except ImportError:
            logger.error("python-docx not installed. Install with: pip install python-docx")
            return None
        except Exception as e:
            logger.error(f"Failed to extract DOCX text: {str(e)}")
            return None

    async def _cleanup_existing_chunks(self, document: Document, db: Session):
        """
        Clean up existing chunks for a document using filter-based deletion.
        This method is more efficient and doesn't require MySQL chunk tracking.
        """
        try:
            # Use filter-based deletion from vector database
            logger.info(f"🗑️ Calling vector store deletion for document_id: {document.document_id}")
            deletion_counts = await self.document_processor.vector_store.delete_document_chunks(
                document_id=document.document_id,
                google_drive_id=document.google_drive_id
            )

            # Log deletion results
            total_deleted = sum(count for count in deletion_counts.values() if isinstance(count, int))
            if total_deleted > 0:
                logger.info(f"🧹 Successfully deleted {total_deleted} chunks from vector database")
                for collection, count in deletion_counts.items():
                    if count > 0:
                        logger.info(f"   {collection}: {count} chunks deleted")
            else:
                logger.warning(f"⚠️ No chunks were deleted from vector database - this might indicate a metadata mismatch")

            # Clean up any existing chunk records from database (legacy cleanup)
            existing_chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == document.id).all()
            chunk_count = len(existing_chunks)

            if existing_chunks:
                for chunk in existing_chunks:
                    db.delete(chunk)
                db.commit()
                logger.info(f"Cleaned up {chunk_count} legacy chunk records from database")

            # Log vector database cleanup results
            total_collections = len([k for k, v in deletion_counts.items() if v != 0])
            if total_collections > 0:
                logger.info(f"Cleaned up chunks from {total_collections} vector collections for document {document.google_drive_name}")
            else:
                logger.info(f"No existing chunks found for document {document.google_drive_name}")

        except Exception as e:
            logger.error(f"Failed to cleanup existing chunks: {str(e)}")
            db.rollback()

    async def _store_chunk_metadata(self, document: Document, processing_result: Dict[str, Any], db: Session):
        """
        Store minimal chunk metadata for legacy compatibility and monitoring.
        Most chunk information is now stored in vector database metadata.
        This method will be phased out in favor of vector-only storage.
        """
        try:
            # Get chunk count for document tracking
            chunks_created = processing_result.get("chunks_created", 0)

            if chunks_created == 0:
                logger.warning(f"No chunks created for document {document.google_drive_name}")
                return

            # Store minimal tracking records (legacy compatibility)
            # In the future, this will be removed entirely
            for i in range(chunks_created):
                chunk = DocumentChunk(
                    document_id=document.id,
                    chunk_id=f"{document.document_id}_chunk_{i:03d}",
                    chunk_index=i,
                    vector_collection="tracked_in_vector_db",  # Placeholder
                    vector_point_id="tracked_in_vector_db"     # Placeholder
                )
                db.add(chunk)

            db.commit()
            logger.info(f"Stored {chunks_created} minimal chunk tracking records for document {document.google_drive_name}")
            logger.info("Note: Full chunk metadata is stored in vector database. MySQL chunk storage is legacy.")

        except Exception as e:
            logger.error(f"Failed to store chunk metadata: {str(e)}")
            db.rollback()

    async def handle_document_deletion(self, file_id: str) -> Dict[str, Any]:
        """Handle deletion of a document from Google Drive"""
        db = SessionLocal()
        try:
            # Find the document
            document = db.query(Document).filter(Document.google_drive_id == file_id).first()

            if not document:
                logger.info(f"Document with file_id {file_id} not found in database")
                return {
                    "success": True,
                    "action": "skipped",
                    "reason": "Document not found in database"
                }

            logger.info(f"Handling deletion of document: {document.google_drive_name}")

            # Create sync log
            sync_log = DocumentSyncLog(
                document_id=document.id,
                operation_type="delete",
                sync_status="started",
                triggered_by="webhook"
            )
            db.add(sync_log)
            db.commit()

            try:
                # Clean up chunks from vector database
                logger.info(f"🧹 Starting vector database cleanup for document: {document.google_drive_name}")
                logger.info(f"   Document ID: {document.document_id}")
                logger.info(f"   Google Drive ID: {document.google_drive_id}")

                await self._cleanup_existing_chunks(document, db)

                logger.info(f"✅ Vector database cleanup completed for: {document.google_drive_name}")

                # Mark document as deleted (soft delete)
                document.sync_status = "deleted"
                document.deleted_at = datetime.utcnow()
                document.is_active = False

                # Update sync log
                sync_log.sync_status = "completed"
                sync_log.completed_at = datetime.utcnow()

                db.commit()

                logger.info(f"Successfully deleted document: {document.google_drive_name}")
                return {
                    "success": True,
                    "action": "deleted",
                    "document_id": document.document_id
                }

            except Exception as e:
                error_message = str(e)
                logger.error(f"Failed to delete document {document.google_drive_name}: {error_message}")

                sync_log.sync_status = "failed"
                sync_log.error_message = error_message
                sync_log.completed_at = datetime.utcnow()

                db.commit()

                return {
                    "success": False,
                    "error": error_message,
                    "document_id": document.document_id
                }

        finally:
            db.close()

    def _generate_document_id(self, file_name: str, google_drive_id: str = None) -> str:
        """Generate internal document ID using both filename and Google Drive ID for uniqueness"""
        # Use both filename and Google Drive ID to ensure uniqueness
        if google_drive_id:
            # Combine filename and Google Drive ID for unique hash
            unique_string = f"{file_name}_{google_drive_id}"
        else:
            # Fallback to just filename (for backward compatibility)
            unique_string = file_name

        return hashlib.md5(unique_string.encode()).hexdigest()[:16]

    def _classify_document_type(self, file_name: str) -> str:
        """Classify document type based on filename"""
        name_lower = file_name.lower()

        if any(keyword in name_lower for keyword in ['course', 'catalog', 'curriculum']):
            return 'course_catalog'
        elif any(keyword in name_lower for keyword in ['fee', 'cost', 'price', 'tuition']):
            return 'fee_structure'
        elif any(keyword in name_lower for keyword in ['placement', 'job', 'career']):
            return 'placement_data'
        elif any(keyword in name_lower for keyword in ['policy', 'rule', 'guideline']):
            return 'assessment_policies'
        elif any(keyword in name_lower for keyword in ['support', 'help', 'guide']):
            return 'support_guidelines'
        else:
            return 'general_info'

    def _get_file_path(self, file_obj: Dict[str, Any]) -> Optional[str]:
        """
        Get file path from Google Drive file object.
        Simple implementation for single folder support - no nested folders.
        Support team can upload/update/delete files in the monitored folder.
        """
        try:
            file_name = file_obj.get("name")
            if not file_name:
                return None

            # For single folder setup, we just return the filename
            # The folder context is already handled by the webhook monitoring
            # This keeps it simple for support team operations
            return file_name

        except Exception as e:
            logger.error(f"Failed to get file path for file: {e}")
            return file_obj.get("name") if file_obj else None

    def _parse_drive_timestamp(self, timestamp_str: Optional[str]) -> Optional[datetime]:
        """Parse Google Drive timestamp string"""
        if not timestamp_str:
            return None

        try:
            # Google Drive uses RFC 3339 format
            from dateutil import parser
            return parser.parse(timestamp_str).replace(tzinfo=None)
        except Exception as e:
            logger.error(f"Failed to parse timestamp {timestamp_str}: {str(e)}")
            return None
