import psycopg2
import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
DB_URL = os.getenv('DATABASE_SYNC_URL')
DB_NAME = os.getenv('DB_NAME', 'sapfs_db')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASS = os.getenv('DB_PASS')
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')

def check_row_counts():
    if DB_URL:
        conn = psycopg2.connect(DB_URL.replace('+psycopg2', ''))
    elif DB_PASS:
        conn = psycopg2.connect(dbname=DB_NAME, user=DB_USER, password=DB_PASS, host=DB_HOST, port=DB_PORT)
    else:
        raise RuntimeError("Set DATABASE_SYNC_URL or DB_PASS in environment / .env")
    cur = conn.cursor()
    cur.execute("""
        SELECT table_name 
        FROM information_schema.tables 
        WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
        ORDER BY table_name;
    """)
    tables = [row[0] for row in cur.fetchall()]
    print("=== DATABASE TABLE ROW COUNTS ===")
    total_rows = 0
    for t in tables:
        cur.execute(f'SELECT COUNT(*) FROM "{t}"')
        count = cur.fetchone()[0]
        total_rows += count
        print(f"  {t}: {count} rows")
    print(f"\nTOTAL ROWS ACROSS ALL {len(tables)} TABLES: {total_rows}")
    conn.close()

if __name__ == '__main__':
    check_row_counts()
