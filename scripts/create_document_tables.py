#!/usr/bin/env python3
"""
Database Migration Script for Document Tracking Tables
Creates the new document tracking tables for Google Drive integration.
"""

import sys
import os
from datetime import datetime

# Add project root to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import create_engine, text
from app.config import settings
from app.db.session import SessionLocal
from app.db.base import Base

# Import the new models to register them
from app.db.models.documents import Document, DocumentChunk, DocumentSyncLog

def create_document_tables():
    """Create document tracking tables"""
    print(f"Starting document tables creation at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    try:
        # Create engine
        engine = create_engine(settings.DATABASE_URL)

        # Create tables
        print("Creating document tracking tables...")
        Base.metadata.create_all(bind=engine, tables=[
            Document.__table__,
            DocumentChunk.__table__,
            DocumentSyncLog.__table__
        ])

        print("Document tracking tables created successfully!")

        # Verify tables were created
        db = SessionLocal()
        try:
            # Test table existence by trying to query each table
            table_names = []
            test_tables = ['documents', 'document_chunks', 'document_sync_logs']

            for table_name in test_tables:
                try:
                    db.execute(text(f"SELECT 1 FROM {table_name} LIMIT 1")).fetchone()
                    table_names.append(table_name)
                except Exception:
                    pass  # Table doesn't exist or can't be accessed

            print(f"Verified tables created: {', '.join(table_names)}")

            if len(table_names) == 3:
                print("All document tracking tables created successfully!")
                return True
            else:
                print(f"Warning: Expected 3 tables, found {len(table_names)}")
                return False

        finally:
            db.close()

    except Exception as e:
        print(f"Error creating document tables: {e}")
        return False

def main():
    """Main function"""
    print("Document Tables Creation Script")
    print("=" * 50)

    success = create_document_tables()

    if success:
        print("\nDocument tables creation completed successfully!")
        print("\nNext steps:")
        print("1. The Google Drive webhook integration is now ready")
        print("2. Documents will be automatically tracked and synchronized")
        print("3. Vector database cleanup will work properly for deleted documents")
    else:
        print("\nDocument tables creation failed!")
        print("Please check the error messages above and try again.")
        sys.exit(1)

if __name__ == "__main__":
    main()
