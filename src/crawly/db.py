import sqlite3
from dataclasses import dataclass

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


def init_db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:", check_same_thread=False)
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


@dataclass
class CrawlStats:
    total: int
    internal: int
    external: int
    ok: int
    warnings: int
    errors: int


def get_stats(conn: sqlite3.Connection) -> CrawlStats:
    row = conn.execute(
        """
        SELECT
            COUNT(*),
            SUM(is_internal),
            SUM(NOT is_internal),
            SUM(status_code BETWEEN 200 AND 299),
            SUM(status_code BETWEEN 300 AND 399),
            SUM(status_code >= 400 OR status_code = 0)
        FROM urls WHERE crawled_at IS NOT NULL
        """
    ).fetchone()
    return CrawlStats(
        total=row[0],
        internal=row[1] or 0,
        external=row[2] or 0,
        ok=row[3] or 0,
        warnings=row[4] or 0,
        errors=row[5] or 0,
    )
