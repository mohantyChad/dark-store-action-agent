import sqlite3
from contextlib import contextmanager
from app.config import settings


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_session(db_path: str | None = None):
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> None:
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS skus (
                sku_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                brand TEXT NOT NULL,
                category TEXT NOT NULL,
                pack_size TEXT NOT NULL,
                price_inr REAL NOT NULL,
                stock_qty INTEGER NOT NULL,
                bin_location TEXT NOT NULL,
                dietary_tag TEXT NOT NULL,
                promo_eligible INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS sop_rules (
                sop_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                issue_type TEXT NOT NULL,
                rule_text TEXT NOT NULL,
                allow_multi_pack INTEGER NOT NULL DEFAULT 0,
                bogo_restricted INTEGER NOT NULL DEFAULT 0,
                action_type TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS staged_actions (
                action_id TEXT PRIMARY KEY,
                sku_id TEXT NOT NULL,
                issue_type TEXT NOT NULL,
                quantity INTEGER NOT NULL,
                sop_id TEXT NOT NULL,
                substitute_sku_id TEXT,
                substitute_qty INTEGER NOT NULL DEFAULT 0,
                english_summary TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tickets (
                ticket_id TEXT PRIMARY KEY,
                ticket_type TEXT NOT NULL,
                sku_id TEXT NOT NULL,
                sop_id TEXT NOT NULL,
                summary TEXT NOT NULL,
                picker_id TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS store_metrics (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                orders_total INTEGER NOT NULL,
                orders_fulfilled INTEGER NOT NULL,
                seconds_saved INTEGER NOT NULL,
                exceptions_resolved INTEGER NOT NULL,
                shrinkage_logged INTEGER NOT NULL
            );
            """
        )
