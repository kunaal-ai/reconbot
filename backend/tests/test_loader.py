"""Milestone 2: CSV loader, validation, quarantine."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from reconbot.datagen import CSV_COLUMNS, generate_trade_files
from reconbot.engine.loader import load_trades_pair
from reconbot.engine.models import TradeRow


def _write_row(path: Path, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


def test_load_generated_csvs_clean(tmp_path: Path) -> None:
    internal = tmp_path / "internal_trades.csv"
    external = tmp_path / "external_trades.csv"
    generate_trade_files(
        500,
        error_rate=0.0,
        seed=1,
        as_of=pd.Timestamp("2025-01-15"),
        internal_path=internal,
        external_path=external,
    )
    qdir = tmp_path / "quarantine"
    result = load_trades_pair(
        internal,
        external,
        quarantine_dir=qdir,
        as_of=date(2025, 6, 1),
        quarantine_basename="q.csv",
    )
    assert result.quarantine_rows == 0
    assert result.quarantine_path is None
    assert len(result.internal) > 0 and len(result.external) > 0
    assert list(result.internal.columns) == CSV_COLUMNS


def test_quarantine_bad_trade_id_and_writes_file(tmp_path: Path) -> None:
    good = {
        "trade_id": "TRD-0000000001",
        "isin": "US0378331005",
        "asset_class": "EQUITY",
        "quantity": 100,
        "price": 10.50,
        "currency": "USD",
        "counterparty": "GOLDMAN_SACHS",
        "trade_date": "2025-01-02",
        "settlement_date": "2025-01-06",
        "status": "PENDING",
    }
    bad = {**good, "trade_id": "BAD-1"}
    internal = tmp_path / "i.csv"
    external = tmp_path / "e.csv"
    _write_row(internal, [good, bad])
    _write_row(external, [good])
    qpath = tmp_path / "quarantine" / "q.csv"
    result = load_trades_pair(
        internal,
        external,
        quarantine_dir=qpath.parent,
        as_of=date(2025, 6, 1),
        quarantine_basename=qpath.name,
    )
    assert result.quarantine_path == qpath
    assert result.quarantine_rows >= 1
    qdf = pd.read_csv(qpath)
    assert "failure_reason" in qdf.columns
    assert (qdf["failure_reason"] == "invalid_trade_id_prefix").any()


def test_duplicate_trade_id_quarantined(tmp_path: Path) -> None:
    row = {
        "trade_id": "TRD-0000000001",
        "isin": "US0378331005",
        "asset_class": "EQUITY",
        "quantity": 100,
        "price": 10.50,
        "currency": "USD",
        "counterparty": "GOLDMAN_SACHS",
        "trade_date": "2025-01-02",
        "settlement_date": "2025-01-06",
        "status": "PENDING",
    }
    internal = tmp_path / "i.csv"
    external = tmp_path / "e.csv"
    _write_row(internal, [row, row])
    _write_row(external, [row])
    result = load_trades_pair(
        internal,
        external,
        quarantine_dir=tmp_path / "q",
        as_of=date(2025, 6, 1),
        quarantine_basename="dup.csv",
    )
    assert result.quarantine_rows >= 2
    assert result.internal.empty
    assert len(result.external) == 1


def test_future_trade_quarantined(tmp_path: Path) -> None:
    row = {
        "trade_id": "TRD-0000000001",
        "isin": "US0378331005",
        "asset_class": "EQUITY",
        "quantity": 100,
        "price": 10.50,
        "currency": "USD",
        "counterparty": "GOLDMAN_SACHS",
        "trade_date": "2026-01-02",
        "settlement_date": "2026-01-06",
        "status": "PENDING",
    }
    internal = tmp_path / "i.csv"
    external = tmp_path / "e.csv"
    _write_row(internal, [row])
    _write_row(external, [row])
    result = load_trades_pair(
        internal,
        external,
        quarantine_dir=tmp_path / "q",
        as_of=date(2025, 6, 1),
        quarantine_basename="fut.csv",
    )
    assert result.quarantine_rows >= 1
    qdf = pd.read_csv(result.quarantine_path)
    assert (qdf["failure_reason"] == "trade_date_in_future").any()


def test_trade_row_accepts_valid_row() -> None:
    m = TradeRow(
        trade_id="TRD-1",
        isin="US0378331005",
        asset_class="EQUITY",
        quantity=1,
        price=1.0,
        currency="USD",
        counterparty="X",
        trade_date=date(2025, 1, 1),
        settlement_date=date(2025, 1, 3),
        status="PENDING",
    )
    assert m.trade_id == "TRD-1"
