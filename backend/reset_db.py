import psycopg2
import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
DB_URL = os.getenv('DATABASE_SYNC_URL')
DB_NAME = os.getenv('DB_NAME', 'sapfs_db')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASS = os.getenv('DB_PASS')
DB_HOST = os.getenv('DB_HOST', 'localhost')

def reset_db():
    if DB_URL:
        conn = psycopg2.connect(DB_URL.replace('+psycopg2', ''))
    elif DB_PASS:
        conn = psycopg2.connect(dbname=DB_NAME, user=DB_USER, password=DB_PASS, host=DB_HOST)
    else:
        raise RuntimeError("Set DATABASE_SYNC_URL or DB_PASS in environment / .env")
    conn.autocommit = True
    cur = conn.cursor()

    print("Dropping and recreating public schema...")
    cur.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public; GRANT ALL ON SCHEMA public TO postgres; GRANT ALL ON SCHEMA public TO PUBLIC;")
    
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    schema1 = os.path.join(base_dir, "database", "migrations", "001_initial_schema.sql")
    schema2 = os.path.join(base_dir, "database", "migrations", "v2", "002_advanced_features.sql")
    seed = os.path.join(base_dir, "database", "seeds", "001_seed_data.sql")
    
    for filepath in [schema1, schema2, seed]:
        if os.path.exists(filepath):
            print(f"Executing {os.path.basename(filepath)}...")
            with open(filepath, 'r', encoding='utf-8') as f:
                sql = f.read()
            cur.execute(sql)
        else:
            print(f"Warning: File not found {filepath}")
            
    conn.close()
    print("Database reset and initial seed data re-applied successfully!")

if __name__ == '__main__':
    reset_db()
