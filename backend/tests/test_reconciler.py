"""Milestone 3: reconciliation engine."""

from __future__ import annotations

from datetime import date

import pandas as pd

from reconbot.engine.reconciler import (
    BREAK_MATCHED,
    BREAK_OTHER,
    BREAK_PRICE,
    BREAK_QUANTITY,
    DUPLICATE,
    MISSING_INTERNAL,
    MISSING_EXTERNAL,
    reconcile,
    score_severity,
)


def _row(
    tid: str,
    *,
    qty: int = 100,
    price: float = 10.0,
    settlement: str = "2025-01-10",
    trade_date: str = "2025-01-08",
    cp: str = "JP_MORGAN",
) -> dict:
    return {
        "trade_id": tid,
        "isin": "US0378331005",
        "asset_class": "EQUITY",
        "quantity": qty,
        "price": price,
        "currency": "USD",
        "counterparty": cp,
        "trade_date": trade_date,
        "settlement_date": settlement,
        "status": "PENDING",
    }


def test_score_severity_tiers() -> None:
    as_of = date(2025, 1, 1)
    assert score_severity(quantity=1, price=1, settlement_date=date(2025, 1, 5), as_of=as_of) == 1
    assert score_severity(quantity=2000, price=10, settlement_date=date(2025, 1, 5), as_of=as_of) == 2
    assert (
        score_severity(quantity=15_000, price=10, settlement_date=date(2025, 1, 5), as_of=as_of) == 3
    )


def test_two_trades_both_matched() -> None:
    i = pd.DataFrame([_row("TRD-0000000001"), _row("TRD-0000000002")])
    e = i.copy()
    res, summary = reconcile(i, e, as_of=date(2025, 6, 1))
    assert summary["total_trades"] == 2
    assert summary["matched"] == 2
    assert summary["total_breaks"] == 0
    assert res["break_type"].tolist() == [BREAK_MATCHED, BREAK_MATCHED]


def test_price_break() -> None:
    i = pd.DataFrame([_row("TRD-0000000001", price=10.0)])
    e = pd.DataFrame([_row("TRD-0000000001", price=10.10)])
    res, summary = reconcile(i, e, as_of=date(2025, 6, 1), price_tolerance=0.01)
    assert summary["matched"] == 0
    assert summary["total_breaks"] == 1
    assert res.iloc[0]["break_type"] == BREAK_PRICE
    assert abs(float(res.iloc[0]["price_delta"]) - 0.10) < 1e-6


def test_quantity_break() -> None:
    i = pd.DataFrame([_row("TRD-0000000001", qty=100)])
    e = pd.DataFrame([_row("TRD-0000000001", qty=99)])
    res, summary = reconcile(i, e, as_of=date(2025, 6, 1))
    assert res.iloc[0]["break_type"] == BREAK_QUANTITY
    assert res.iloc[0]["qty_delta"] == -1


def test_missing_external() -> None:
    i = pd.DataFrame([_row("TRD-0000000001")])
    e = pd.DataFrame([_row("TRD-0000000002")])
    res, summary = reconcile(i, e, as_of=date(2025, 6, 1))
    assert set(res["break_type"]) == {MISSING_EXTERNAL, MISSING_INTERNAL}
    assert summary["total_trades"] == 2
    assert summary["matched"] == 0


def test_settlement_mismatch_is_break_other() -> None:
    i = pd.DataFrame([_row("TRD-0000000001", settlement="2025-01-10")])
    e = pd.DataFrame([_row("TRD-0000000001", settlement="2025-01-15")])
    res, _ = reconcile(i, e, as_of=date(2025, 6, 1))
    assert res.iloc[0]["break_type"] == BREAK_OTHER


def test_duplicate_internal_rows() -> None:
    r = _row("TRD-0000000001")
    i = pd.DataFrame([r, r])
    e = pd.DataFrame([r])
    res, summary = reconcile(i, e, as_of=date(2025, 6, 1))
    dup = res[res["break_type"] == DUPLICATE]
    # Key is dirty: two internal lines + one external line → three DUPLICATE outcomes.
    assert len(dup) == 3
    assert summary["total_trades"] == 1


def test_empty_books() -> None:
    res, summary = reconcile(pd.DataFrame(), pd.DataFrame(), as_of=date(2025, 6, 1))
    assert res.empty
    assert summary["total_trades"] == 0
    assert summary["matched"] == 0


def test_quarantine_count_passed_through() -> None:
    i = pd.DataFrame([_row("TRD-1")])
    e = i.copy()
    _, summary = reconcile(i, e, as_of=date(2025, 6, 1), quarantine_count=7)
    assert summary["quarantine_count"] == 7


def test_match_rate_percent() -> None:
    i = pd.DataFrame([_row("TRD-0000000001"), _row("TRD-0000000002", price=1.0)])
    e = pd.DataFrame(
        [_row("TRD-0000000001"), _row("TRD-0000000002", price=5.0)]
    )
    _, summary = reconcile(i, e, as_of=date(2025, 6, 1))
    assert summary["total_trades"] == 2
    assert summary["matched"] == 1
    assert abs(summary["match_rate_pct"] - 50.0) < 1e-3
