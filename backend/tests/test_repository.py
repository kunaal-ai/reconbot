"""Milestone 4: SQLite persistence."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from reconbot.db.repository import ReconRepository
from reconbot.engine.reconciler import BREAK_PRICE, reconcile


def _tiny_summary(**overrides) -> dict:
    base = {
        "total_trades": 2,
        "matched": 1,
        "match_rate_pct": 50.0,
        "total_breaks": 1,
        "breaks_by_type": {BREAK_PRICE: 1},
        "critical_breaks": 0,
        "high_breaks": 0,
        "total_break_notional_usd": 100.0,
        "quarantine_count": 0,
    }
    base.update(overrides)
    return base


def test_insert_run_and_list(tmp_path) -> None:
    db = tmp_path / "r.db"
    repo = ReconRepository(db)
    repo.ensure_schema()
    rid = repo.insert_run(summary=_tiny_summary(), duration_seconds=1.5)
    assert rid == 1
    runs = repo.list_runs()
    assert len(runs) == 1
    assert runs[0].id == 1
    assert runs[0].match_rate_pct == 50.0
    got = repo.get_run(1)
    assert got is not None and got.total_trades == 2


def test_save_breaks_skips_matched(tmp_path) -> None:
    db = tmp_path / "r.db"
    repo = ReconRepository(db)
    i = pd.DataFrame(
        [
            {
                "trade_id": "TRD-1",
                "isin": "US0378331005",
                "asset_class": "EQUITY",
                "quantity": 100,
                "price": 10.0,
                "currency": "USD",
                "counterparty": "JP_MORGAN",
                "trade_date": "2025-01-02",
                "settlement_date": "2025-01-06",
                "status": "PENDING",
            }
        ]
    )
    e = i.copy()
    e.loc[0, "price"] = 10.5
    res, summary = reconcile(i, e, as_of=date(2025, 6, 1))
    rid = repo.insert_run(summary=summary, duration_seconds=0.1)
    n = repo.save_breaks(rid, res)
    assert n == 1
    by_type = repo.get_breaks_by_type_counts(rid)
    assert by_type.get(BREAK_PRICE) == 1


def test_top_counterparties(tmp_path) -> None:
    db = tmp_path / "r.db"
    repo = ReconRepository(db)
    rid = repo.insert_run(summary=_tiny_summary(total_breaks=2), duration_seconds=0.1)
    b = pd.DataFrame(
        [
            {
                "trade_id": "A",
                "break_type": BREAK_PRICE,
                "severity": 2,
                "internal_price": 1.0,
                "external_price": 2.0,
                "price_delta": 1.0,
                "internal_qty": 1,
                "external_qty": 1,
                "qty_delta": 0,
                "notional_usd": 1.0,
                "counterparty": "BANK_A",
                "settlement_date": "2025-01-01",
            },
            {
                "trade_id": "B",
                "break_type": BREAK_PRICE,
                "severity": 2,
                "internal_price": 1.0,
                "external_price": 2.0,
                "price_delta": 1.0,
                "internal_qty": 1,
                "external_qty": 1,
                "qty_delta": 0,
                "notional_usd": 1.0,
                "counterparty": "BANK_A",
                "settlement_date": "2025-01-01",
            },
            {
                "trade_id": "C",
                "break_type": BREAK_PRICE,
                "severity": 2,
                "internal_price": 1.0,
                "external_price": 2.0,
                "price_delta": 1.0,
                "internal_qty": 1,
                "external_qty": 1,
                "qty_delta": 0,
                "notional_usd": 1.0,
                "counterparty": "BANK_B",
                "settlement_date": "2025-01-01",
            },
        ]
    )
    repo.save_breaks(rid, b)
    top = repo.get_top_counterparties(rid, limit=5)
    assert top[0]["counterparty"] == "BANK_A"
    assert top[0]["break_count"] == 2


def test_fetch_breaks_all_matches_saved(tmp_path) -> None:
    db = tmp_path / "r.db"
    repo = ReconRepository(db)
    i = pd.DataFrame(
        [
            {
                "trade_id": "TRD-1",
                "isin": "US0378331005",
                "asset_class": "EQUITY",
                "quantity": 100,
                "price": 10.0,
                "currency": "USD",
                "counterparty": "JP_MORGAN",
                "trade_date": "2025-01-02",
                "settlement_date": "2025-01-06",
                "status": "PENDING",
            }
        ]
    )
    e = i.copy()
    e.loc[0, "price"] = 10.5
    res, summary = reconcile(i, e, as_of=date(2025, 6, 1))
    rid = repo.insert_run(summary=summary, duration_seconds=0.1)
    repo.save_breaks(rid, res)
    all_rows = repo.fetch_breaks_all(rid)
    assert len(all_rows) == 1
    assert all_rows[0]["trade_id"] == "TRD-1"


def test_fetch_breaks_all_empty_run(tmp_path) -> None:
    db = tmp_path / "r.db"
    repo = ReconRepository(db)
    rid = repo.insert_run(summary=_tiny_summary(total_breaks=0), duration_seconds=0.1)
    assert repo.fetch_breaks_all(rid) == []


def test_break_trend_filters_by_run_date(tmp_path) -> None:
    db = tmp_path / "r.db"
    repo = ReconRepository(db)
    old = (date.today() - timedelta(days=30)).isoformat()
    recent = date.today().isoformat()
    repo.insert_run(
        summary=_tiny_summary(match_rate_pct=90.0),
        duration_seconds=0.1,
        run_date=old,
    )
    repo.insert_run(
        summary=_tiny_summary(match_rate_pct=95.0),
        duration_seconds=0.1,
        run_date=recent,
    )
    trend = repo.get_break_trend(days=7)
    assert len(trend) == 1
    assert trend[0]["match_rate_pct"] == 95.0
