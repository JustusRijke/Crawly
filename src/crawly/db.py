import sqlite3
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS urls (
    url         TEXT PRIMARY KEY,
    status_code INTEGER,
    is_internal BOOLEAN NOT NULL,
    found_on    TEXT NOT NULL,
    language    TEXT,
    crawled_at  TEXT
);
"""


@dataclass
class UrlRow:
    url: str
    status_code: int | None
    is_internal: bool
    found_on: str
    language: str | None
    crawled_at: str | None


def init_db(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("DROP TABLE IF EXISTS urls")
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def add_url(
    conn: sqlite3.Connection,
    url: str,
    is_internal: bool,
    found_on: str,
    language: str | None = None,
) -> bool:
    """Insert a URL if it doesn't exist. Returns True if inserted."""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO urls (url, is_internal, found_on, language) VALUES (?, ?, ?, ?)",
        (url, is_internal, found_on, language),
    )
    conn.commit()
    return cursor.rowcount > 0


def mark_crawled(
    conn: sqlite3.Connection,
    url: str,
    status_code: int,
    crawled_at: str,
) -> None:
    conn.execute(
        "UPDATE urls SET status_code = ?, crawled_at = ? WHERE url = ?",
        (status_code, crawled_at, url),
    )
    conn.commit()


def get_pending_internal(conn: sqlite3.Connection) -> str | None:
    row = conn.execute(
        "SELECT url FROM urls WHERE crawled_at IS NULL AND is_internal = 1 LIMIT 1"
    ).fetchone()
    return row[0] if row else None


def get_all_rows(conn: sqlite3.Connection) -> list[UrlRow]:
    rows = conn.execute(
        "SELECT url, status_code, is_internal, found_on, language, crawled_at FROM urls"
    ).fetchall()
    return [UrlRow(*row) for row in rows]
