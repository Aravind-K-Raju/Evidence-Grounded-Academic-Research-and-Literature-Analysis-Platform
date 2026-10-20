import os
from pathlib import Path
from dotenv import load_dotenv
import pymysql

# Load environment variables
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = int(os.getenv("DB_PORT", 3306))
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "research_paper_system")

def init_database():
    print(f"Connecting to MySQL at {DB_HOST}:{DB_PORT} as {DB_USER}...")
    
    # Connect without specifying database first to ensure it is created
    conn = pymysql.connect(
        host=DB_HOST,
        port=DB_PORT,
        user=DB_USER,
        password=DB_PASSWORD,
        autocommit=True
    )
    
    try:
        with conn.cursor() as cursor:
            # 1. Execute schema.sql
            schema_path = Path(__file__).parent.parent / "database" / "schema.sql"
            print(f"Reading schema from: {schema_path}")
            with open(schema_path, "r", encoding="utf-8") as f:
                schema_sql = f.read()
            
            for statement in schema_sql.split(";"):
                stmt = statement.strip()
                if stmt:
                    cursor.execute(stmt)
            print("Schema initialized successfully.")

            cursor.execute(f"USE {DB_NAME};")

            # 2. Check for newly added columns if table already existed prior
            cursor.execute("SHOW COLUMNS FROM papers;")
            columns = [row[0] for row in cursor.fetchall()]
            
            if "source" not in columns:
                print("Adding column 'source' to papers table...")
                cursor.execute("ALTER TABLE papers ADD COLUMN source VARCHAR(50) DEFAULT 'arXiv' AFTER id;")
                
            if "external_id" not in columns:
                print("Adding column 'external_id' to papers table...")
                cursor.execute("ALTER TABLE papers ADD COLUMN external_id VARCHAR(100) NULL AFTER source;")
                
            cursor.execute("SHOW INDEX FROM papers;")
            indexes = [row[2] for row in cursor.fetchall()]
            if "uq_source_external_id" not in indexes:
                print("Adding unique index 'uq_source_external_id' to papers table...")
                cursor.execute("ALTER TABLE papers ADD UNIQUE KEY uq_source_external_id (source, external_id);")

            # 3. Check if papers table already has data
            cursor.execute("SELECT COUNT(*) FROM papers;")
            count = cursor.fetchone()[0]
            print(f"Current papers count: {count}")
            
            if count == 0:
                seed_path = Path(__file__).parent.parent / "database" / "seed_data.sql"
                print(f"Seeding development fixture data from: {seed_path}")
                with open(seed_path, "r", encoding="utf-8") as f:
                    seed_sql = f.read()
                
                for statement in seed_sql.split(";"):
                    stmt = statement.strip()
                    if stmt:
                        cursor.execute(stmt)
                
                cursor.execute("SELECT COUNT(*) FROM papers;")
                new_count = cursor.fetchone()[0]
                print(f"Seeding complete. Total papers in DB: {new_count}")
            else:
                print(f"Papers table already contains {count} records.")
                
            # Verify tables
            cursor.execute("SHOW TABLES;")
            tables = [row[0] for row in cursor.fetchall()]
            print(f"Tables in {DB_NAME}: {tables}")
            
    finally:
        conn.close()

if __name__ == "__main__":
    init_database()
