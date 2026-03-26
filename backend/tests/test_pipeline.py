"""Milestone 5: full pipeline."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from reconbot.datagen import generate_trade_files
from reconbot.db.repository import ReconRepository
from reconbot.services.pipeline import run_pipeline


def test_pipeline_end_to_end(tmp_path: Path) -> None:
    internal = tmp_path / "internal_trades.csv"
    external = tmp_path / "external_trades.csv"
    generate_trade_files(
        200,
        error_rate=0.0,
        seed=3,
        as_of=pd.Timestamp("2025-03-01"),
        internal_path=internal,
        external_path=external,
    )

    db = tmp_path / "hist.db"
    qdir = tmp_path / "quarantine"

    result = run_pipeline(
        internal_path=internal,
        external_path=external,
        quarantine_dir=qdir,
        database_path=db,
        as_of=date(2025, 6, 1),
    )

    assert result.run_id == 1
    assert result.duration_seconds > 0
    assert result.summary["total_trades"] > 0
    assert not result.results.empty

    repo = ReconRepository(db)
    run = repo.get_run(1)
    assert run is not None
    assert run.matched == result.summary["matched"]
    assert run.duration_seconds == pytest.approx(result.duration_seconds)


def test_pipeline_missing_csv_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        run_pipeline(
            internal_path=tmp_path / "nope.csv",
            external_path=tmp_path / "nope2.csv",
            quarantine_dir=tmp_path / "q",
            database_path=tmp_path / "db.sqlite",
        )


def test_pipeline_writes_handoff_when_exports_dir_set(tmp_path: Path) -> None:
    internal = tmp_path / "internal_trades.csv"
    external = tmp_path / "external_trades.csv"
    generate_trade_files(
        40,
        error_rate=0.0,
        seed=7,
        as_of=pd.Timestamp("2025-03-01"),
        internal_path=internal,
        external_path=external,
    )
    exp = tmp_path / "exp"
    result = run_pipeline(
        internal_path=internal,
        external_path=external,
        quarantine_dir=tmp_path / "q",
        database_path=tmp_path / "db.sqlite",
        exports_dir=exp,
    )
    assert result.handoff_summary_csv is not None
    assert result.handoff_breaks_csv is not None
    assert result.handoff_summary_csv.is_file()
    assert result.handoff_breaks_csv.is_file()
