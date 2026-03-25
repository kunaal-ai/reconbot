"""SQLite DDL for ReconBot (Milestone 4)."""

from __future__ import annotations

import sqlite3

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS run_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_date TEXT NOT NULL,
    run_timestamp TEXT NOT NULL,
    status TEXT NOT NULL,
    error_message TEXT,
    total_trades INTEGER NOT NULL,
    matched INTEGER NOT NULL,
    match_rate_pct REAL NOT NULL,
    total_breaks INTEGER NOT NULL,
    critical_breaks INTEGER NOT NULL,
    high_breaks INTEGER NOT NULL,
    duration_seconds REAL NOT NULL,
    quarantine_count INTEGER NOT NULL DEFAULT 0,
    internal_rows_loaded INTEGER,
    external_rows_loaded INTEGER
);

CREATE TABLE IF NOT EXISTS breaks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    trade_id TEXT NOT NULL,
    break_type TEXT NOT NULL,
    severity INTEGER NOT NULL,
    internal_price REAL,
    external_price REAL,
    price_delta REAL,
    internal_qty INTEGER,
    external_qty INTEGER,
    qty_delta INTEGER,
    notional_usd REAL,
    counterparty TEXT,
    settlement_date TEXT,
    resolved INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES run_log(id)
);

CREATE INDEX IF NOT EXISTS idx_breaks_run_id ON breaks(run_id);
CREATE INDEX IF NOT EXISTS idx_breaks_run_type ON breaks(run_id, break_type);
CREATE INDEX IF NOT EXISTS idx_breaks_run_sev ON breaks(run_id, severity);
CREATE INDEX IF NOT EXISTS idx_run_log_ts ON run_log(run_timestamp);
"""


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables and indexes if missing."""

    conn.executescript(SCHEMA_SQL)
    conn.commit()
