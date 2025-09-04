import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.db.session import engine
from sqlalchemy import text

def column_exists(connection, table_name, column_name):
    """Check if a column exists in a table"""
    try:
        result = connection.execute(text(f"""
            SELECT COUNT(*) 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = '{table_name}' 
            AND COLUMN_NAME = '{column_name}'
        """))
        return result.fetchone()[0] > 0
    except Exception:
        return False

def index_exists(connection, table_name, index_name):
    """Check if an index exists on a table"""
    try:
        result = connection.execute(text(f"""
            SELECT COUNT(*) 
            FROM INFORMATION_SCHEMA.STATISTICS 
            WHERE TABLE_SCHEMA = DATABASE() 
            AND TABLE_NAME = '{table_name}' 
            AND INDEX_NAME = '{index_name}'
        """))
        return result.fetchone()[0] > 0
    except Exception:
        return False

def enhance_database():
    """Add all missing columns to existing MySQL tables"""
    print("=== DATABASE ENHANCEMENT SCRIPT (FIXED) ===")
    
    # Define columns to add for each table
    columns_to_add = {
        'email': [
            ('sender_email', 'VARCHAR(255)'),
            ('recipient_email', 'VARCHAR(255)'),
            ('message_date', 'DATETIME'),
            ('labels', 'JSON'),
            ('message_size', 'INT'),
            ('has_attachments', 'BOOLEAN DEFAULT FALSE'),
        ],
        'inbound_email_analysis': [
            ('to_email', 'VARCHAR(255)'),
            ('urgency_score', 'FLOAT'),
            ('auto_response_eligible', 'BOOLEAN DEFAULT FALSE'),
            ('sentiment_score', 'FLOAT'),
            ('language_detected', 'VARCHAR(10)'),
        ],
        'outbound_email_analysis': [
            ('overall_score', 'FLOAT'),
            ('response_time_hours', 'FLOAT'),
            ('improvement_suggestions', 'LONGTEXT'),
            ('rag_processing_time', 'FLOAT'),
            ('claims_extracted', 'INT'),
            ('evidence_found', 'INT'),
            ('confidence_score', 'FLOAT'),
        ]
    }
    
    # Define indexes to create
    indexes_to_create = [
        ('email', 'idx_email_identifier', 'email_identifier'),
        ('email', 'idx_email_thread_id', 'thread_id'),
        ('email', 'idx_email_created_at', 'created_at'),
        ('email', 'idx_email_is_inbound', 'is_inbound'),
        ('email', 'idx_email_sender', 'sender_email'),
        ('email', 'idx_email_message_date', 'message_date'),
        ('inbound_email_analysis', 'idx_inbound_email_id', 'email_id'),
        ('inbound_email_analysis', 'idx_inbound_priority', 'priority'),
        ('inbound_email_analysis', 'idx_inbound_type', 'type'),
        ('inbound_email_analysis', 'idx_inbound_responded', 'responded'),
        ('inbound_email_analysis', 'idx_inbound_created_at', 'created_at'),
        ('outbound_email_analysis', 'idx_outbound_email_id', 'email_id'),
        ('outbound_email_analysis', 'idx_outbound_factual_accuracy', 'factual_accuracy'),
        ('outbound_email_analysis', 'idx_outbound_overall_score', 'overall_score'),
        ('outbound_email_analysis', 'idx_outbound_created_at', 'created_at'),
        ('alerts', 'idx_alert_email_id', 'email_id'),
        ('alerts', 'idx_alert_type', 'type'),
        ('alerts', 'idx_alert_severity', 'severity'),
        ('alerts', 'idx_alert_created_at', 'created_at'),
    ]
    
    # Composite indexes
    composite_indexes = [
        ('email', 'idx_email_inbound_date', 'is_inbound, created_at'),
        ('inbound_email_analysis', 'idx_inbound_priority_responded', 'priority, responded'),
    ]
    
    try:
        with engine.connect() as connection:
            print(" Connected to database successfully!")
            
            # Add missing columns
            print("\n🔧 Adding missing columns...")
            column_count = 0
            
            for table_name, columns in columns_to_add.items():
                for column_name, column_definition in columns:
                    column_count += 1
                    if not column_exists(connection, table_name, column_name):
                        try:
                            sql = f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}"
                            connection.execute(text(sql))
                            connection.commit()
                            print(f"   {column_count:2d}.  Added {column_name} to {table_name}")
                        except Exception as e:
                            print(f"   {column_count:2d}. ❌ Error adding {column_name}: {str(e)}")
                    else:
                        print(f"   {column_count:2d}. ⚠️  Column {column_name} already exists in {table_name}")
            
            # Add performance indexes
            print("\n🚀 Adding performance indexes...")
            index_count = 0
            
            # Single column indexes
            for table_name, index_name, column_name in indexes_to_create:
                index_count += 1
                if not index_exists(connection, table_name, index_name):
                    try:
                        sql = f"CREATE INDEX {index_name} ON {table_name}({column_name})"
                        connection.execute(text(sql))
                        connection.commit()
                        print(f"   {index_count:2d}.  Created index {index_name}")
                    except Exception as e:
                        print(f"   {index_count:2d}. ❌ Error creating {index_name}: {str(e)}")
                else:
                    print(f"   {index_count:2d}. ⚠️  Index {index_name} already exists")
            
            # Composite indexes
            for table_name, index_name, columns in composite_indexes:
                index_count += 1
                if not index_exists(connection, table_name, index_name):
                    try:
                        sql = f"CREATE INDEX {index_name} ON {table_name}({columns})"
                        connection.execute(text(sql))
                        connection.commit()
                        print(f"   {index_count:2d}.  Created composite index {index_name}")
                    except Exception as e:
                        print(f"   {index_count:2d}. ❌ Error creating {index_name}: {str(e)}")
                else:
                    print(f"   {index_count:2d}. ⚠️  Composite index {index_name} already exists")
            
            # Verify enhancements
            print("\n📊 Verifying enhancements...")
            
            # Check email table structure
            result = connection.execute(text("DESCRIBE email"))
            email_columns = [row[0] for row in result.fetchall()]
            print(f" Email table now has {len(email_columns)} columns")
            
            # Check inbound analysis table structure
            result = connection.execute(text("DESCRIBE inbound_email_analysis"))
            inbound_columns = [row[0] for row in result.fetchall()]
            print(f" InboundEmailAnalysis table now has {len(inbound_columns)} columns")
            
            # Check outbound analysis table structure
            result = connection.execute(text("DESCRIBE outbound_email_analysis"))
            outbound_columns = [row[0] for row in result.fetchall()]
            print(f" OutboundEmailAnalysis table now has {len(outbound_columns)} columns")
            
            # Check indexes
            result = connection.execute(text("SHOW INDEX FROM email"))
            email_indexes = len(result.fetchall())
            print(f" Email table now has {email_indexes} indexes")
            
            print("\n🎉 Database enhancement completed successfully!")
            
    except Exception as e:
        print(f"❌ Database enhancement failed: {str(e)}")
        return False
    
    print("=== ENHANCEMENT COMPLETED ===")
    return True

def test_enhanced_database():
    """Test the enhanced database functionality"""
    print("\n=== TESTING ENHANCED DATABASE ===")
    
    try:
        with engine.connect() as connection:
            # Test new columns exist by checking table structure
            result = connection.execute(text("DESCRIBE email"))
            email_columns = [row[0] for row in result.fetchall()]
            
            new_email_columns = ['sender_email', 'recipient_email', 'message_date', 'labels', 'message_size', 'has_attachments']
            found_columns = [col for col in new_email_columns if col in email_columns]
            print(f" Found {len(found_columns)}/{len(new_email_columns)} new email columns")
            
            # Test inbound analysis columns
            result = connection.execute(text("DESCRIBE inbound_email_analysis"))
            inbound_columns = [row[0] for row in result.fetchall()]
            
            new_inbound_columns = ['to_email', 'urgency_score', 'auto_response_eligible', 'sentiment_score', 'language_detected']
            found_inbound = [col for col in new_inbound_columns if col in inbound_columns]
            print(f" Found {len(found_inbound)}/{len(new_inbound_columns)} new inbound analysis columns")
            
            # Test outbound analysis columns
            result = connection.execute(text("DESCRIBE outbound_email_analysis"))
            outbound_columns = [row[0] for row in result.fetchall()]
            
            new_outbound_columns = ['overall_score', 'response_time_hours', 'improvement_suggestions', 'rag_processing_time', 'claims_extracted', 'evidence_found', 'confidence_score']
            found_outbound = [col for col in new_outbound_columns if col in outbound_columns]
            print(f" Found {len(found_outbound)}/{len(new_outbound_columns)} new outbound analysis columns")
            
            # Test email count
            result = connection.execute(text("SELECT COUNT(*) FROM email"))
            email_count = result.fetchone()[0]
            print(f" Email table accessible! Found {email_count} emails")
            
    except Exception as e:
        print(f"❌ Enhanced database test failed: {str(e)}")
        return False
    
    print("=== ENHANCED DATABASE TEST COMPLETED ===")
    return True

if __name__ == "__main__":
    # Run database enhancement
    if enhance_database():
        # Test the enhanced database
        test_enhanced_database()
    else:
        print("❌ Enhancement failed, skipping tests")