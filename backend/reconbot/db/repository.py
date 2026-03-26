"""Persistence for reconciliation runs and breaks (Milestone 4)."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import numpy as np
import pandas as pd

from reconbot.db.schema import init_db
from reconbot.engine.reconciler import BREAK_MATCHED


def _maybe_int(val: Any) -> int | None:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    return int(val)


def _maybe_float(val: Any) -> float | None:
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    return float(val)


@contextmanager
def db_connection(path: Path | str) -> Iterator[sqlite3.Connection]:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


@dataclass(frozen=True, slots=True)
class RunRow:
    id: int
    run_date: str
    run_timestamp: str
    status: str
    error_message: str | None
    total_trades: int
    matched: int
    match_rate_pct: float
    total_breaks: int
    critical_breaks: int
    high_breaks: int
    duration_seconds: float
    quarantine_count: int
    internal_rows_loaded: int | None
    external_rows_loaded: int | None


class ReconRepository:
    """All DB access for runs and breaks."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)

    def ensure_schema(self) -> None:
        with db_connection(self.db_path) as conn:
            init_db(conn)

    def insert_run(
        self,
        *,
        summary: dict[str, Any],
        duration_seconds: float,
        run_date: date | str | None = None,
        run_timestamp: datetime | None = None,
        status: str = "completed",
        error_message: str | None = None,
        internal_rows_loaded: int | None = None,
        external_rows_loaded: int | None = None,
    ) -> int:
        """Insert a ``run_log`` row and return ``run_id``."""

        ts = run_timestamp or datetime.now(timezone.utc)
        ts_str = ts.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
        rd = run_date
        if rd is None:
            rd = ts.date()
        if isinstance(rd, date):
            rd = rd.isoformat()

        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute(
                """
                INSERT INTO run_log (
                    run_date, run_timestamp, status, error_message,
                    total_trades, matched, match_rate_pct, total_breaks,
                    critical_breaks, high_breaks, duration_seconds, quarantine_count,
                    internal_rows_loaded, external_rows_loaded
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rd,
                    ts_str,
                    status,
                    error_message,
                    int(summary["total_trades"]),
                    int(summary["matched"]),
                    float(summary["match_rate_pct"]),
                    int(summary["total_breaks"]),
                    int(summary["critical_breaks"]),
                    int(summary["high_breaks"]),
                    float(duration_seconds),
                    int(summary.get("quarantine_count", 0)),
                    internal_rows_loaded,
                    external_rows_loaded,
                ),
            )
            return int(cur.lastrowid)

    def set_duration_seconds(self, run_id: int, duration_seconds: float) -> None:
        """Update wall-clock duration after persistence (includes DB writes)."""

        with db_connection(self.db_path) as conn:
            init_db(conn)
            conn.execute(
                "UPDATE run_log SET duration_seconds = ? WHERE id = ?",
                (float(duration_seconds), run_id),
            )

    def save_breaks(self, run_id: int, results: pd.DataFrame) -> int:
        """Persist non-``MATCHED`` rows from ``reconcile`` results. Returns row count."""

        if results.empty:
            return 0
        df = results[results["break_type"] != BREAK_MATCHED]
        if df.empty:
            return 0

        rows: list[tuple] = []
        for _, row in df.iterrows():
            rows.append(
                (
                    run_id,
                    str(row["trade_id"]),
                    str(row["break_type"]),
                    int(row["severity"]),
                    _maybe_float(row.get("internal_price")),
                    _maybe_float(row.get("external_price")),
                    _maybe_float(row.get("price_delta")),
                    _maybe_int(row.get("internal_qty")),
                    _maybe_int(row.get("external_qty")),
                    _maybe_int(row.get("qty_delta")),
                    _maybe_float(row.get("notional_usd")),
                    str(row["counterparty"]) if pd.notna(row.get("counterparty")) else None,
                    str(row["settlement_date"])
                    if pd.notna(row.get("settlement_date"))
                    else None,
                    0,
                )
            )

        with db_connection(self.db_path) as conn:
            init_db(conn)
            conn.executemany(
                """
                INSERT INTO breaks (
                    run_id, trade_id, break_type, severity,
                    internal_price, external_price, price_delta,
                    internal_qty, external_qty, qty_delta,
                    notional_usd, counterparty, settlement_date, resolved
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return len(rows)

    def list_runs(self, *, limit: int = 50, offset: int = 0) -> list[RunRow]:
        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute(
                """
                SELECT * FROM run_log
                ORDER BY run_timestamp DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            )
            return [_row_to_run(r) for r in cur.fetchall()]

    def get_run(self, run_id: int) -> RunRow | None:
        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute("SELECT * FROM run_log WHERE id = ?", (run_id,))
            row = cur.fetchone()
            return _row_to_run(row) if row else None

    def get_break_trend(self, days: int = 7) -> list[dict[str, Any]]:
        """Completed runs with ``run_date`` on or after (today − ``days``), oldest first."""

        cutoff_str = (date.today() - timedelta(days=days)).isoformat()
        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute(
                """
                SELECT run_date, match_rate_pct, run_timestamp, id
                FROM run_log
                WHERE status = 'completed' AND run_date >= ?
                ORDER BY run_timestamp ASC
                """,
                (cutoff_str,),
            )
            return [
                {
                    "run_id": int(r["id"]),
                    "run_date": str(r["run_date"]),
                    "run_timestamp": str(r["run_timestamp"]),
                    "match_rate_pct": float(r["match_rate_pct"]),
                }
                for r in cur.fetchall()
            ]

    def get_top_counterparties(self, run_id: int, *, limit: int = 5) -> list[dict[str, Any]]:
        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute(
                """
                SELECT counterparty, COUNT(*) AS break_count
                FROM breaks
                WHERE run_id = ? AND counterparty IS NOT NULL
                GROUP BY counterparty
                ORDER BY break_count DESC
                LIMIT ?
                """,
                (run_id, limit),
            )
            return [{"counterparty": r["counterparty"], "break_count": r["break_count"]} for r in cur.fetchall()]

    def get_breaks_by_type_counts(self, run_id: int) -> dict[str, int]:
        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute(
                """
                SELECT break_type, COUNT(*) AS c FROM breaks WHERE run_id = ? GROUP BY break_type
                """,
                (run_id,),
            )
            return {str(r["break_type"]): int(r["c"]) for r in cur.fetchall()}

    def count_breaks(
        self,
        run_id: int,
        *,
        break_type: str | None = None,
        severity: int | None = None,
    ) -> int:
        conditions = ["run_id = ?"]
        params: list[Any] = [run_id]
        if break_type is not None:
            conditions.append("break_type = ?")
            params.append(break_type)
        if severity is not None:
            conditions.append("severity = ?")
            params.append(severity)
        where = " AND ".join(conditions)
        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute(f"SELECT COUNT(*) AS c FROM breaks WHERE {where}", params)
            return int(cur.fetchone()["c"])

    def get_breaks_page(
        self,
        run_id: int,
        *,
        limit: int = 100,
        offset: int = 0,
        break_type: str | None = None,
        severity: int | None = None,
    ) -> list[dict[str, Any]]:
        conditions = ["run_id = ?"]
        params: list[Any] = [run_id]
        if break_type is not None:
            conditions.append("break_type = ?")
            params.append(break_type)
        if severity is not None:
            conditions.append("severity = ?")
            params.append(severity)
        where = " AND ".join(conditions)
        q = f"""
            SELECT id, run_id, trade_id, break_type, severity,
                   internal_price, external_price, price_delta,
                   internal_qty, external_qty, qty_delta,
                   notional_usd, counterparty, settlement_date, resolved
            FROM breaks
            WHERE {where}
            ORDER BY id
            LIMIT ? OFFSET ?
        """
        list_params = [*params, limit, offset]
        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute(q, list_params)
            return [_break_row_to_dict(r) for r in cur.fetchall()]

    def fetch_breaks_all(self, run_id: int) -> list[dict[str, Any]]:
        """All break rows for ``run_id`` (for CSV / BI handoff)."""

        q = """
            SELECT id, run_id, trade_id, break_type, severity,
                   internal_price, external_price, price_delta,
                   internal_qty, external_qty, qty_delta,
                   notional_usd, counterparty, settlement_date, resolved
            FROM breaks
            WHERE run_id = ?
            ORDER BY id
        """
        with db_connection(self.db_path) as conn:
            init_db(conn)
            cur = conn.execute(q, (run_id,))
            return [_break_row_to_dict(r) for r in cur.fetchall()]


def _break_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "run_id": int(row["run_id"]),
        "trade_id": str(row["trade_id"]),
        "break_type": str(row["break_type"]),
        "severity": int(row["severity"]),
        "internal_price": row["internal_price"],
        "external_price": row["external_price"],
        "price_delta": row["price_delta"],
        "internal_qty": row["internal_qty"],
        "external_qty": row["external_qty"],
        "qty_delta": row["qty_delta"],
        "notional_usd": row["notional_usd"],
        "counterparty": row["counterparty"],
        "settlement_date": row["settlement_date"],
        "resolved": int(row["resolved"]),
    }


def _row_to_run(row: sqlite3.Row) -> RunRow:
    return RunRow(
        id=int(row["id"]),
        run_date=str(row["run_date"]),
        run_timestamp=str(row["run_timestamp"]),
        status=str(row["status"]),
        error_message=row["error_message"],
        total_trades=int(row["total_trades"]),
        matched=int(row["matched"]),
        match_rate_pct=float(row["match_rate_pct"]),
        total_breaks=int(row["total_breaks"]),
        critical_breaks=int(row["critical_breaks"]),
        high_breaks=int(row["high_breaks"]),
        duration_seconds=float(row["duration_seconds"]),
        quarantine_count=int(row["quarantine_count"]),
        internal_rows_loaded=row["internal_rows_loaded"],
        external_rows_loaded=row["external_rows_loaded"],
    )
