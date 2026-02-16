import csv
import sqlite3
import threading
from pathlib import Path

from openpyxl import Workbook
from openpyxl.worksheet.table import Table, TableStyleInfo

from .db import get_all_rows

COLUMNS = ["url", "status_code", "is_internal", "found_on", "language", "crawled_at"]


def dump_output(conn: sqlite3.Connection, path: Path) -> None:
    if path.suffix == ".xlsx":
        _dump_xlsx(conn, path)
    else:
        _dump_csv(conn, path)


def _dump_csv(conn: sqlite3.Connection, path: Path) -> None:
    rows = get_all_rows(conn)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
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


def _dump_xlsx(conn: sqlite3.Connection, path: Path) -> None:
    rows = get_all_rows(conn)
    wb = Workbook()
    ws = wb.active
    ws.append(COLUMNS)
    for row in rows:
        ws.append(
            [
                row.url,
                row.status_code,
                row.is_internal,
                row.found_on,
                row.language,
                row.crawled_at,
            ]
        )
    if rows:
        last_row = len(rows) + 1
        last_col = chr(ord("A") + len(COLUMNS) - 1)
        table = Table(displayName="CrawlyResults", ref=f"A1:{last_col}{last_row}")
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium9", showRowStripes=True
        )
        ws.add_table(table)
    wb.save(path)


class PeriodicDump:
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
        dump_output(self._conn, self._path)
        self._schedule()
