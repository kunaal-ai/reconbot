"""Tableau CSV export."""

import sqlite3
from pathlib import Path

from reconbot.db.schema import init_db
from reconbot.services.tableau_export import export_tableau_csvs


def test_export_tableau_csvs_writes_headers_and_rows(tmp_path: Path) -> None:
    db = tmp_path / "recon_history.db"
    conn = sqlite3.connect(db)
    init_db(conn)
    conn.execute(
        """
        INSERT INTO run_log (
            run_date, run_timestamp, status, total_trades, matched,
            match_rate_pct, total_breaks, critical_breaks, high_breaks,
            duration_seconds, quarantine_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "2025-01-01",
            "2025-01-01T12:00:00",
            "success",
            100,
            99,
            99.0,
            1,
            0,
            1,
            1.5,
            0,
        ),
    )
    conn.execute(
        """
        INSERT INTO breaks (
            run_id, trade_id, break_type, severity, resolved
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (1, "T-1", "price", 2, 0),
    )
    conn.commit()
    conn.close()

    out_dir = tmp_path / "tableau_export"
    run_log_csv, breaks_csv = export_tableau_csvs(db, out_dir)

    assert run_log_csv.read_text(encoding="utf-8").startswith("id,")
    text = breaks_csv.read_text(encoding="utf-8")
    assert "run_id" in text and "T-1" in text


def test_export_tableau_csvs_missing_db(tmp_path: Path) -> None:
    missing = tmp_path / "nope.db"
    try:
        export_tableau_csvs(missing, tmp_path / "out")
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("expected FileNotFoundError")
