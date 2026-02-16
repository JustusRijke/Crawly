import csv
import sqlite3
import threading
from pathlib import Path

from .db import get_all_rows


def dump_csv(conn: sqlite3.Connection, path: Path) -> None:
    rows = get_all_rows(conn)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["url", "status_code", "is_internal", "found_on", "language", "crawled_at"]
        )
        for row in rows:
            writer.writerow(
                [
                    row.url,
                    row.status_code,
                    row.is_internal,
                    row.found_on,
                    row.language,
                    row.crawled_at,
                ]
            )


class PeriodicCsvDump:
    def __init__(
        self, conn: sqlite3.Connection, path: Path, interval: float = 1.0
    ) -> None:
        self._conn = conn
        self._path = path
        self._interval = interval
        self._timer: threading.Timer | None = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        self._schedule()

    def stop(self) -> None:
        self._stop_event.set()
        if self._timer:
            self._timer.cancel()

    def _schedule(self) -> None:
        if self._stop_event.is_set():
            return
        self._timer = threading.Timer(self._interval, self._tick)
        self._timer.daemon = True
        self._timer.start()

    def _tick(self) -> None:
        dump_csv(self._conn, self._path)
        self._schedule()
