"""Export SQLite reconciliation tables to CSV for Tableau (Option A — text file connector)."""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

def export_tableau_csvs(database_path: Path, out_dir: Path) -> tuple[Path, Path]:
    """Dump ``run_log`` and ``breaks`` to ``out_dir`` as CSV with headers.

    Returns ``(run_log.csv path, breaks.csv path)``.
    """

    if not database_path.is_file():
        msg = f"Database not found: {database_path}"
        raise FileNotFoundError(msg)

    out_dir.mkdir(parents=True, exist_ok=True)

    def _dump(conn: sqlite3.Connection, sql: str, csv_path: Path) -> Path:
        cur = conn.execute(sql)
        colnames = [d[0] for d in cur.description]
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(colnames)
            writer.writerows(cur)
        return csv_path

    with sqlite3.connect(database_path) as conn:
        run_log = _dump(conn, "SELECT * FROM run_log", out_dir / "run_log.csv")
        breaks = _dump(conn, "SELECT * FROM breaks", out_dir / "breaks.csv")
    return run_log, breaks
