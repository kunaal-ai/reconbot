"""Milestone 7: scheduled pipeline helpers."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from reconbot.config import Settings
from reconbot.main import create_app
from reconbot.scheduler import (
    SCHEDULER_JOB_ID,
    create_background_scheduler,
    run_scheduled_pipeline,
)


def test_run_scheduled_pipeline_success(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = tmp_path / "h.db"
    internal = tmp_path / "int.csv"
    external = tmp_path / "ext.csv"
    internal.write_text("trade_id,trade_date,counterparty,direction,quantity,price,currency\n")
    external.write_text("trade_id,trade_date,counterparty,direction,quantity,price,currency\n")
    qdir = tmp_path / "q"
    qdir.mkdir()
    monkeypatch.setenv("DATABASE_PATH", str(db))
    monkeypatch.setenv("INTERNAL_TRADES_PATH", str(internal))
    monkeypatch.setenv("EXTERNAL_TRADES_PATH", str(external))
    monkeypatch.setenv("QUARANTINE_DIR", str(qdir))
    settings = Settings()
    with patch("reconbot.scheduler.run_pipeline") as mock_run:
        mock_run.return_value = MagicMock(
            run_id=1,
            duration_seconds=0.1,
            summary={"total_breaks": 0},
        )
        run_scheduled_pipeline(settings)
    mock_run.assert_called_once()


def test_run_scheduled_pipeline_missing_files_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "h.db"))
    monkeypatch.setenv("INTERNAL_TRADES_PATH", str(tmp_path / "missing_int.csv"))
    monkeypatch.setenv("EXTERNAL_TRADES_PATH", str(tmp_path / "missing_ext.csv"))
    monkeypatch.setenv("QUARANTINE_DIR", str(tmp_path / "q"))
    settings = Settings()
    with patch("reconbot.scheduler.run_pipeline", side_effect=FileNotFoundError("no file")):
        run_scheduled_pipeline(settings)  # does not raise


def test_create_background_scheduler_registers_job() -> None:
    settings = Settings(
        schedule_timezone="UTC",
        schedule_hour=7,
        schedule_minute=30,
    )
    sched = create_background_scheduler(settings)
    try:
        jobs = sched.get_jobs()
        assert len(jobs) == 1
        assert jobs[0].id == SCHEDULER_JOB_ID
    finally:
        if sched.running:
            sched.shutdown(wait=False)


def test_create_background_scheduler_bad_timezone() -> None:
    settings = Settings(schedule_timezone="Not/A_Real_Zone")
    with pytest.raises(ValueError, match="Invalid schedule timezone"):
        create_background_scheduler(settings)


def test_app_lifespan_starts_scheduler_when_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SCHEDULE_ENABLED", "true")
    monkeypatch.setenv("SCHEDULE_TIMEZONE", "UTC")
    app = create_app()
    with TestClient(app):
        pass
