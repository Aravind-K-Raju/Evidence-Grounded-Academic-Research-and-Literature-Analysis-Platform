import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import text
from app.database.connection import engine

def migrate():
    print("Starting database migration for search history parameter preservation...")
    with engine.connect() as conn:
        columns = [row[0] for row in conn.execute(text("DESCRIBE search_history")).fetchall()]
        print(f"Current columns in search_history: {columns}")
        
        if "mode" not in columns:
            print("Adding 'mode' column to search_history...")
            conn.execute(text("ALTER TABLE search_history ADD COLUMN mode VARCHAR(50) DEFAULT 'lexical'"))
            conn.commit()
            print("Successfully added 'mode' column.")
            
        if "top_k" not in columns:
            print("Adding 'top_k' column to search_history...")
            conn.execute(text("ALTER TABLE search_history ADD COLUMN top_k INT DEFAULT 10"))
            conn.commit()
            print("Successfully added 'top_k' column.")
            
        if "input_type" not in columns:
            print("Adding 'input_type' column to search_history...")
            conn.execute(text("ALTER TABLE search_history ADD COLUMN input_type VARCHAR(50) DEFAULT 'single_line'"))
            conn.commit()
            print("Successfully added 'input_type' column.")
            
        updated_columns = [row[0] for row in conn.execute(text("DESCRIBE search_history")).fetchall()]
        print(f"Updated columns in search_history: {updated_columns}")

if __name__ == "__main__":
    migrate()
