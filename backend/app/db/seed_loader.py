"""Idempotent, opt-in demo seed loader for fresh SAPFS databases.

Executes database/seeds/001_seed_data.sql only when invoked explicitly and only
when the database has been initialized by Alembic and has zero existing users.
Never modifies or duplicates data in already-populated databases.
"""
import logging
import os
import sys
from pathlib import Path

import psycopg2

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings

logger = logging.getLogger("sapfs.seed")
logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")


def _resolve_seed_path() -> Path:
    candidates = [
        Path(os.environ["SAPFS_SEED_FILE"]) if os.environ.get("SAPFS_SEED_FILE") else None,
        BACKEND_DIR.parent / "database" / "seeds" / "001_seed_data.sql",
        Path("/app/database/seeds/001_seed_data.sql"),
    ]
    for cand in candidates:
        if cand is not None and cand.is_file():
            return cand
    raise FileNotFoundError("Demo seed script 001_seed_data.sql not found")


def _normalize_sync_url(raw_url: str) -> str:
    return raw_url.replace("+asyncpg", "").replace("postgresql+psycopg2://", "postgresql://")


def load_demo_seed_if_empty(sync_url: str | None = None) -> bool:
    """Load demo seed SQL iff Alembic schema exists and users/students are empty.

    Returns True if seed SQL was executed, False if skipped safely.
    """
    dsn = _normalize_sync_url(sync_url or os.getenv("DATABASE_SYNC_URL") or settings.DATABASE_SYNC_URL)
    seed_path = _resolve_seed_path()

    conn = psycopg2.connect(dsn)
    try:
        conn.autocommit = False
        with conn.cursor() as cur:
            cur.execute("SELECT to_regclass('public.alembic_version'), to_regclass('public.users'), to_regclass('public.students')")
            av_tbl, users_tbl, students_tbl = cur.fetchone()
            if not av_tbl or not users_tbl or not students_tbl:
                raise RuntimeError(
                    "Database schema is not initialized via Alembic. Run `alembic upgrade head` first."
                )

            cur.execute("SELECT COUNT(*) FROM users")
            user_count = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(*) FROM students")
            student_count = int(cur.fetchone()[0])
            if user_count > 0 or student_count > 0:
                logger.info(
                    "Skipping demo seed: database already contains %d users and %d students.",
                    user_count,
                    student_count,
                )
                conn.rollback()
                return False

            sql_text = seed_path.read_text(encoding="utf-8")
            cur.execute(sql_text)
        conn.commit()
        logger.info("Loaded demo seed data cleanly from %s.", seed_path)
        return True
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    load_demo_seed_if_empty()
