"""Milestone 9: CSV export for Tableau / BI."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from reconbot.db.repository import ReconRepository
from reconbot.engine.reconciler import BREAK_PRICE, reconcile
from reconbot.services.handoff import export_run_handoff


def test_export_run_handoff_not_found(tmp_path: Path) -> None:
    db = tmp_path / "x.db"
    repo = ReconRepository(db)
    repo.ensure_schema()
    out = tmp_path / "exp"
    with pytest.raises(ValueError, match="not found"):
        export_run_handoff(repo, 99, out)


def test_export_run_handoff_writes_csvs(tmp_path: Path) -> None:
    db = tmp_path / "x.db"
    repo = ReconRepository(db)
    i = pd.DataFrame(
        [
            {
                "trade_id": "T1",
                "isin": "US0378331005",
                "asset_class": "EQUITY",
                "quantity": 10,
                "price": 1.0,
                "currency": "USD",
                "counterparty": "CP",
                "trade_date": "2025-01-02",
                "settlement_date": "2025-01-06",
                "status": "PENDING",
            }
        ]
    )
    e = i.copy()
    e.loc[0, "price"] = 2.0
    res, summary = reconcile(i, e, as_of=date(2025, 1, 10))
    rid = repo.insert_run(summary=summary, duration_seconds=0.05)
    repo.save_breaks(rid, res)

    exp = tmp_path / "exports"
    s_path, b_path = export_run_handoff(repo, rid, exp)

    assert s_path == exp / f"run_{rid}_summary.csv"
    assert b_path == exp / f"run_{rid}_breaks.csv"
    assert s_path.is_file() and b_path.is_file()

    summ = pd.read_csv(s_path)
    assert len(summ) == 1
    assert int(summ.iloc[0]["id"]) == rid
    assert "breaks_by_type_json" in summ.columns

    br = pd.read_csv(b_path)
    assert len(br) == 1
    assert br.iloc[0]["break_type"] == BREAK_PRICE
