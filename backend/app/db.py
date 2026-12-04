"""
db.py

SQLite WAL connection helpers for `opgg_vip_cache.db`.
All read endpoints use `PRAGMA query_only=ON;` to guarantee zero lock contention.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.config import CACHE_DB_PATH


@contextmanager
def get_cache_readonly_conn(db_path: Path = CACHE_DB_PATH) -> Iterator[sqlite3.Connection]:
    """
    Open a read-only SQLite connection to `opgg_vip_cache.db` with Row factory.
    """
    if not db_path.exists():
        raise FileNotFoundError(
            f"Materialized cache DB not found at {db_path}. "
            "Run `python backend/scripts/build_materialized_db.py` first."
        )
    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA query_only = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def get_cache_rw_conn(db_path: Path = CACHE_DB_PATH) -> Iterator[sqlite3.Connection]:
    """
    Open a read-write SQLite connection (WAL mode) for updating `player_identities`.
    """
    conn = sqlite3.connect(str(db_path), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()
