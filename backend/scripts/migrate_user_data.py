import sys
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import text
from app.database.connection import engine

def migrate():
    print("Starting database migration for user-scoped search history...")
    with engine.connect() as conn:
        # Check if user_id column exists in search_history
        columns = [row[0] for row in conn.execute(text("DESCRIBE search_history")).fetchall()]
        
        if "user_id" not in columns:
            print("Adding user_id column and foreign key to search_history...")
            # Delete old orphaned anonymous searches
            conn.execute(text("DELETE FROM search_history"))
            conn.commit()
            
            # Add user_id column
            conn.execute(text("ALTER TABLE search_history ADD COLUMN user_id INT NOT NULL"))
            conn.execute(text("ALTER TABLE search_history ADD CONSTRAINT fk_search_history_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE"))
            conn.commit()
            print("Successfully added user_id column with CASCADE foreign key.")
        else:
            print("user_id column already exists in search_history.")

if __name__ == "__main__":
    migrate()
