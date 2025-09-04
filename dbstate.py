import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from app.db.session import engine
from sqlalchemy import text

def check_database_state():
    """Check current state of MySQL database"""
    print("=== DATABASE STATE CHECK ===")
    
    try:
        with engine.connect() as connection:
            # Check existing tables
            result = connection.execute(text("SHOW TABLES"))
            tables = result.fetchall()
            
            print(f"Found {len(tables)} existing tables:")
            for table in tables:
                print(f"   - {table[0]}")
            
            # Check structure of each table
            for table in tables:
                table_name = table[0]
                print(f"\n📋 Structure of table '{table_name}':")
                result = connection.execute(text(f"DESCRIBE {table_name}"))
                columns = result.fetchall()
                
                for col in columns:
                    field, type_, null, key, default, extra = col
                    print(f"   {field}: {type_} {'(PK)' if key == 'PRI' else ''}")
                    
    except Exception as e:
        print(f"❌ Database check failed: {str(e)}")
        return False
    
    print("\n=== DATABASE CHECK COMPLETED ===")
    return True

if __name__ == "__main__":
    check_database_state()