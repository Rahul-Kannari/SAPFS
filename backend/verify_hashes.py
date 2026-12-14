# pyrefly: ignore [missing-import]
import os, psycopg2, bcrypt
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))
db_url = os.getenv("DATABASE_SYNC_URL")
if db_url:
    conn = psycopg2.connect(db_url.replace("+psycopg2", ""))
elif os.getenv("DB_PASS"):
    conn = psycopg2.connect(dbname=os.getenv("DB_NAME", "sapfs_db"), user=os.getenv("DB_USER", "postgres"), password=os.environ["DB_PASS"], host=os.getenv("DB_HOST", "localhost"))
else:
    raise RuntimeError("Set DATABASE_SYNC_URL or DB_PASS in environment / .env")
cur = conn.cursor()
emails = ['admin@sapfs.edu', 'dr.sharma@sapfs.edu', 'arjun.kumar@student.sapfs.edu']
cur.execute('SELECT email, hashed_password FROM users WHERE email = ANY(%s)', (emails,))
pw_map = {
    'admin@sapfs.edu': 'Admin@123',
    'dr.sharma@sapfs.edu': 'Faculty@123',
    'arjun.kumar@student.sapfs.edu': 'Student@123'
}
for email, h in cur.fetchall():
    ok = bcrypt.checkpw(pw_map[email].encode(), h.encode())
    print(email + ': ' + ('OK' if ok else 'FAIL') + ' hash=' + h[:10])
conn.close()
